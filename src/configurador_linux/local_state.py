"""Arquivos fixos do destino, backups privados e serialização entre instâncias."""

from contextlib import contextmanager
from dataclasses import dataclass
import base64
import fcntl
from hashlib import sha256
import json
import os
from pathlib import Path
from secrets import token_hex
import stat

from .security import Invalid, directory, text

MAX_CONFIG = 4 * 1024 * 1024
MAX_BACKUP = 16 * 1024 * 1024
BACKUP_ID = r"[0-9a-f]{32}"


@dataclass(frozen=True)
class File:
    data: bytes
    mode: int

    def stamp(self):
        return [sha256(self.data).hexdigest(), self.mode]


def _read_at(parent, name, limit):
    try:
        fd = os.open(name, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW, dir_fd=parent)
    except FileNotFoundError:
        return None
    with os.fdopen(fd, "rb") as file:
        before = os.fstat(fd)
        mode = stat.S_IMODE(before.st_mode)
        if (before.st_uid != os.getuid() or not stat.S_ISREG(before.st_mode)
                or mode & 0o7022 or before.st_size > limit):
            raise Invalid("Arquivo local não é regular, privado para escrita ou está acima do limite.")
        data = file.read(limit + 1)
        after = os.fstat(fd)
        if len(data) > limit or before.st_mtime_ns != after.st_mtime_ns or before.st_ctime_ns != after.st_ctime_ns:
            raise Invalid("O arquivo mudou durante a leitura.")
        return File(data, mode)


def read(path, limit=MAX_CONFIG):
    with directory(path.parent) as parent:
        return _read_at(parent, path.name, limit)


def read_optional(path, limit=MAX_CONFIG):
    """Como read, mas uma pasta ainda inexistente equivale a arquivo ausente."""
    try:
        return read(path, limit)
    except FileNotFoundError:
        return None


def ensure_parent(path):
    """Criar as pastas do destino sem seguir links simbólicos."""
    if not path.is_absolute() or ".." in path.parts:
        raise Invalid("Caminho local inválido.")
    fd = os.open("/", os.O_DIRECTORY | os.O_RDONLY)
    try:
        for part in path.parent.parts[1:]:
            try:
                os.mkdir(part, 0o700, dir_fd=fd)
            except FileExistsError:
                pass
            child = os.open(part, os.O_DIRECTORY | os.O_NOFOLLOW | os.O_RDONLY, dir_fd=fd)
            os.close(fd)
            fd = child
    finally:
        os.close(fd)


def replace(path, expected, desired, limit=MAX_CONFIG):
    """Não seguir links. Comparar novamente imediatamente antes de substituir."""
    with directory(path.parent) as parent:
        tmp = ".configurador-" + token_hex(16)
        if desired is not None:
            fd = os.open(tmp, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600, dir_fd=parent)
        try:
            if desired is not None:
                with os.fdopen(fd, "wb") as file:
                    file.write(desired.data)
                    file.flush()
                    os.fchmod(file.fileno(), desired.mode)
                    os.fsync(file.fileno())
            if _read_at(parent, path.name, limit) != expected:
                raise Invalid("O arquivo mudou; gere uma nova prévia.")
            if desired is None:
                if expected is not None:
                    os.unlink(path.name, dir_fd=parent)
            elif expected is None:
                os.link(tmp, path.name, src_dir_fd=parent, dst_dir_fd=parent, follow_symlinks=False)
            else:
                os.replace(tmp, path.name, src_dir_fd=parent, dst_dir_fd=parent)
            os.fsync(parent)
        finally:
            if desired is not None:
                try:
                    os.unlink(tmp, dir_fd=parent)
                except FileNotFoundError:
                    pass


def ensure_private(path):
    if not path.is_absolute() or ".." in path.parts:
        raise Invalid("Diretório local inválido.")
    with directory(Path("/")) as root:
        fd = os.dup(root)
        try:
            for part in path.parts[1:]:
                try:
                    os.mkdir(part, 0o700, dir_fd=fd)
                except FileExistsError:
                    pass
                child = os.open(part, os.O_DIRECTORY | os.O_NOFOLLOW | os.O_RDONLY, dir_fd=fd)
                os.close(fd)
                fd = child
            info = os.fstat(fd)
            if info.st_uid != os.getuid() or stat.S_IMODE(info.st_mode) != 0o700:
                raise Invalid("O diretório do configurador deve pertencer ao usuário e ter modo 0700.")
        finally:
            os.close(fd)


def pack(file):
    return None if file is None else {"data": base64.b64encode(file.data).decode(), "mode": file.mode}


def unpack(value):
    if value is None:
        return None
    if not isinstance(value, dict) or set(value) != {"data", "mode"}:
        raise Invalid("Backup local inválido.")
    mode = value["mode"]
    if type(mode) is not int or not 0 <= mode <= 0o777 or mode & 0o022:
        raise Invalid("Modo de arquivo inválido no backup.")
    try:
        data = base64.b64decode(value["data"], validate=True)
    except (TypeError, ValueError):
        raise Invalid("Conteúdo inválido no backup.") from None
    if len(data) > MAX_CONFIG:
        raise Invalid("Arquivo do backup acima do limite.")
    return File(data, mode)


class Backups:
    def __init__(self, root):
        self.root = root

    @contextmanager
    def lock(self):
        ensure_private(self.root)
        with directory(self.root) as parent:
            fd = os.open(".lock", os.O_CREAT | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_RDONLY,
                         0o600, dir_fd=parent)
            try:
                info = os.fstat(fd)
                if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077:
                    raise Invalid("Trava local inválida.")
                try:
                    fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                except BlockingIOError:
                    raise Invalid("Já há outra aplicação ou restauração em andamento.") from None
                yield
            finally:
                os.close(fd)

    def path(self, identifier):
        return self.root / (text(identifier, BACKUP_ID) + ".json")

    def list(self):
        try:
            with directory(self.root) as fd:
                ids = []
                for name in os.listdir(fd):
                    if name.endswith(".json"):
                        try:
                            identifier = text(name[:-5], BACKUP_ID)
                            info = os.stat(name, dir_fd=fd, follow_symlinks=False)
                        except (Invalid, FileNotFoundError):
                            continue
                        if stat.S_ISREG(info.st_mode) and info.st_uid == os.getuid() and stat.S_IMODE(info.st_mode) == 0o600:
                            ids.append((info.st_mtime_ns, identifier))
                return [identifier for _, identifier in sorted(ids, reverse=True)]
        except FileNotFoundError:
            return []

    def get(self, identifier):
        file = read(self.path(identifier), MAX_BACKUP)
        if file is None or file.mode != 0o600:
            raise Invalid("Backup inexistente ou sem permissão privada.")
        try:
            return json.loads(file.data)
        except (ValueError, RecursionError):
            raise Invalid("Backup local inválido.") from None

    def save(self, identifier, journal, create=False):
        path = self.path(identifier)
        old = None if create else read(path, MAX_BACKUP)
        if not create and (old is None or old.mode != 0o600):
            raise Invalid("Backup não pode ser atualizado.")
        data = json.dumps(journal, ensure_ascii=False).encode()
        if len(data) > MAX_BACKUP:
            raise Invalid("Backup acima do limite.")
        replace(path, old, File(data, 0o600), MAX_BACKUP)
