#!/usr/bin/python -I
"""Protocolo fechado das ações PolicyKit; somente biblioteca padrão."""

from collections import Counter
import configparser
from contextlib import contextmanager
import fcntl
from hashlib import sha256
import io
import json
import os
from pathlib import Path
import pwd
import re
import select
import signal
import stat
import subprocess
import sys
import tarfile
from tempfile import TemporaryDirectory
import time


LIBEXEC = Path("/usr/lib/configurador-linux")
PACMAN = "/usr/bin/pacman"
NAME = r"[a-z0-9][a-z0-9@._+-]{0,159}"
VERSION = r"[A-Za-z0-9][A-Za-z0-9.+_:~-]{0,127}"
DIGEST = r"[0-9a-f]{64}"
MAX_HEADER = 512 * 1024
MAX_PACKAGE = 64 * 1024 * 1024
MAX_TAR = 192 * 1024 * 1024
ENV = {"PATH": "/usr/bin", "HOME": "/root", "LC_ALL": "C", "COLUMNS": "0"}


MIRROR_DIR = Path("/etc/pacman.d")
# Comandos fixos: nada do preset nem do usuário entra na linha de comando.
RATE_MIRRORS = "/usr/bin/cachyos-rate-mirrors"
REFLECTOR = "/usr/bin/reflector"
MIRRORS_FAILED = "Não foi possível atualizar os mirrors; a instalação seguiu com os anteriores."


class Refused(ValueError):
    pass


def check(condition, message="Solicitação de instalação inválida."):
    if not condition:
        raise Refused(message)


def token(value, pattern=NAME):
    check(isinstance(value, str) and len(value) <= 512 and re.fullmatch(pattern, value))
    return value


def rows(output):
    result = []
    names = set()
    for line in output.splitlines():
        fields = line.split()
        check(len(fields) == 3, "A prévia do pacman não retornou uma lista inequívoca.")
        repo, name, version = fields
        check(name not in names, "Nome de pacote duplicado na transação.")
        names.add(name)
        result.append((token(repo), token(name), token(version, VERSION)))
    return tuple(sorted(result))


def official_request(targets, expected):
    check(isinstance(targets, (tuple, list)) and 1 <= len(targets) <= 200)
    parsed = tuple(sorted({token(t, NAME + "/" + NAME) for t in targets}))
    check(len(parsed) == len(targets))
    check(isinstance(expected, (tuple, list)) and 1 <= len(expected) <= 4000)
    lines = []
    for row in expected:
        check(isinstance(row, (tuple, list)) and len(row) == 3)
        lines.append(" ".join((token(row[0]), token(row[1]), token(row[2], VERSION))))
    manifest = rows("\n".join(lines))
    check(set(parsed) <= {f"{repo}/{name}" for repo, name, _ in manifest})
    return parsed, manifest


def query(*args):
    result = subprocess.run([PACMAN, *args], cwd="/", env=ENV, stdin=subprocess.DEVNULL,
                            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=100)
    check(result.returncode == 0, "Pacman não conseguiu resolver a transação com as bases locais.")
    return result.stdout


def sync_preview(targets=()):
    return rows(query("-Su", "--needed", "--print", "--print-format", "%r %n %v", *targets))


def preferred_repositories():
    preferred = {}
    for line in query("-Sl").splitlines():
        fields = line.split()
        check(len(fields) >= 3, "Não foi possível confirmar a prioridade dos repositórios.")
        preferred.setdefault(fields[1], fields[0])
    return preferred


def shown_packages(output, expected, local=False):
    """Comparar o resumo do pacman, já sob a trava dele, antes de responder."""
    tail = output.splitlines()
    for index, line in enumerate(tail):
        plain = re.fullmatch(r"Packages \((\d+)\)\s+(.+)", line)
        if plain:
            return (int(plain[1]) == len(expected) and Counter(plain[2].split()) ==
                    Counter(f"{name}-{version}" for _, name, version in expected))
        table = re.fullmatch(
            r"Package \((\d+)\)\s+(?:Old Version\s+)?New Version\s+Net Change(?:\s+Download Size)?\s*", line
        )
        if table:
            if int(table[1]) != len(expected):
                return False
            start_new, start_size = (line.index(key) for key in ("New Version", "Net Change"))
            end_name = line.find("Old Version") if "Old Version" in line else start_new
            start = index + 1
            while start < len(tail) and not tail[start].strip():
                start += 1
            entries = tail[start:start+len(expected)]
            wanted = {(name if local else f"{repo}/{name}", version) for repo, name, version in expected}
            return len(entries) == len(expected) and {
                (row[:end_name].strip(), row[start_new:start_size].strip()) for row in entries
            } == wanted
    return False


PROVIDER_PROMPT = b"Enter a number (default=1): "
PROVIDERS = re.compile(rb":: There are \d+ providers available for ")
DECISION = re.compile(rb"\[(?:Y/n|y/N)\] |Enter (?:a number|a selection)")
MAX_PROVIDERS = 100


def confirm_pacman(args, expected, local=False):
    """Responder só à confirmação final e, nos repositórios, à escolha de provedor.

    A escolha é sempre a padrão do pacman, a mesma da prévia; o resumo efetivo
    ainda precisa ser idêntico ao autorizado. Nunca responder outras perguntas
    nem interromper uma instalação iniciada.
    """
    prompt = b":: Proceed with installation? [Y/n] "
    with subprocess.Popen([PACMAN, "--color", "never", "--noprogressbar", *args],
                          cwd="/", env=ENV, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                          stderr=subprocess.STDOUT) as process:
        output = bytearray()
        approved = False
        answered = providers = 0  # fim da última pergunta de provedor respondida
        deadline = time.monotonic() + 150
        try:
            while True:
                if not approved and not select.select([process.stdout], [], [], max(0, deadline - time.monotonic()))[0]:
                    raise Refused("Pacman não apresentou a confirmação esperada.")
                chunk = process.stdout.read1(65536)
                if not chunk:
                    break
                if approved:
                    continue
                output.extend(chunk)
                check(len(output) <= 2 * MAX_HEADER, "Resumo do pacman acima do limite.")
                pending = bytes(output[answered:])
                if (not local and providers < MAX_PROVIDERS and pending.endswith(PROVIDER_PROMPT)
                        and PROVIDERS.search(pending) and not DECISION.search(pending[:-len(PROVIDER_PROMPT)])):
                    process.stdin.write(b"\n")
                    process.stdin.flush()
                    answered, providers = len(output), providers + 1
                elif output.endswith(prompt):
                    check(shown_packages(output.decode("utf-8", "replace"), expected, local),
                          "O resumo efetivo de instalação diverge da prévia; nenhuma confirmação foi enviada.")
                    # Se uma pergunta anterior apareceu, recusar mesmo quando
                    # a seleção por padrão resultaria no mesmo conjunto.
                    check(not DECISION.search(pending[:-len(prompt)]), "Pacman pediu uma decisão não autorizada.")
                    process.stdin.write(b"y\n")
                    process.stdin.flush()
                    approved = True
                    process.stdin.close()
                elif pending.endswith((b"[Y/n] ", b"[y/N] ")) or re.search(
                    rb"Enter (?:a number|a selection) \([^\n]+\): $", pending
                ):
                    raise Refused("Pacman pediu substituição, chave ou outra decisão não autorizada.")
            check(approved and process.wait() == 0,
                  "Transação não concluída. Confira assinaturas, dependências, espelhos e a trava do pacman.")
        finally:
            if not approved and process.poll() is None:
                # EOF recusa a confirmação e permite ao pacman liberar a
                # própria trava, inclusive quando o formato mudou.
                process.stdin.close()
                process.stdin = None
                try:
                    process.communicate(timeout=20)
                except subprocess.TimeoutExpired:
                    process.send_signal(signal.SIGINT)


@contextmanager
def lock():
    fd = os.open("/run/lock/configurador-linux-packages", os.O_CREAT | os.O_NOFOLLOW | os.O_NONBLOCK |
                 os.O_RDONLY, 0o600)
    try:
        info = os.fstat(fd)
        check(info.st_uid == 0 and stat.S_ISREG(info.st_mode) and stat.S_IMODE(info.st_mode) == 0o600)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise Refused("Já existe outra transação do Configurador de Linux.") from None
        yield
    finally:
        os.close(fd)


class Bounded:
    def __init__(self, file, limit):
        self.file, self.limit = file, limit

    def read(self, size):
        data = self.file.read(min(size, self.limit + 1))
        self.limit -= len(data)
        check(self.limit >= 0, "O conteúdo descompactado excede o limite.")
        return data


META = {".PKGINFO", ".BUILDINFO", ".MTREE"}
INFO_KEYS = {"pkgname", "pkgbase", "xdata", "pkgver", "pkgdesc", "url", "builddate", "packager",
             "size", "arch", "license", "depend", "optdepend", "makedepend", "checkdepend"}


def pkginfo(data, name, version):
    fields = {}
    for line in data.decode("utf-8").splitlines():
        if not line or line.startswith("#"):
            continue
        key, sep, val = line.partition(" = ")
        check(sep and key in INFO_KEYS and val.isprintable() and 0 < len(val) <= 2048,
              "Metadados de pacote AUR fora da cobertura (substitutos, scripts ou campos especiais).")
        fields.setdefault(key, []).append(val)
    check(fields.get("pkgname") == [name] and fields.get("pkgbase", [name]) == [name]
          and fields.get("pkgver") == [version] and fields.get("arch") in (["x86_64"], ["any"]),
          "Nome, versão ou arquitetura do artefato divergem da receita revisada.")
    check(len(fields.get("size", ())) == 1 and fields["size"][0].isascii() and fields["size"][0].isdigit()
          and len(fields["size"][0]) <= 12 and int(fields["size"][0]) <= MAX_TAR)
    for dep in fields.get("depend", ()):
        token(dep, NAME + "(?:(?:<=|>=|=|<|>)" + VERSION + ")?")
    for key in ("xdata", "pkgdesc", "url", "builddate", "packager"):
        check(len(fields.get(key, ())) <= 1)
    check(fields.get("xdata", ["pkgtype=pkg"]) == ["pkgtype=pkg"])
    return fields


def member_allowed(path, name, directory, executable):
    parts = path.split("/")
    check(len(parts) <= 12 and all(re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9+@._ -]{0,191}", p) for p in parts),
          "Caminho de pacote AUR fora da cobertura.")
    stem = name.removesuffix("-bin")
    if path in ("usr", "usr/bin", "usr/share", "usr/share/fonts", "usr/share/man",
                "usr/share/doc", "usr/share/licenses"):
        check(directory)
    elif len(parts) == 3 and parts[:2] == ["usr", "bin"]:
        check(not directory and executable and parts[2] == stem,
              "Somente o executável com nome do pacote é permitido em usr/bin.")
    elif len(parts) >= 4 and "/".join(parts[:3]) in ("usr/share/licenses", "usr/share/doc"):
        check(parts[3] == name and (directory or not executable))
    elif len(parts) in (4, 5) and parts[:3] == ["usr", "share", "fonts"]:
        check(parts[3] in ("TTF", "OTF") and (
            directory and len(parts) == 4
            or not directory and not executable and len(parts) == 5 and parts[4].lower().endswith((".ttf", ".otf"))
        ))
    elif len(parts) in (4, 5) and parts[:3] == ["usr", "share", "man"]:
        check(re.fullmatch(r"man[1-9]", parts[3]) and (directory and len(parts) == 4 or
              not directory and not executable and len(parts) == 5 and parts[4].startswith(stem + ".")))
    else:
        raise Refused("O artefato inclui arquivo ativo ou destino não permitido.")


def inspect_archive(stream, name, version, output=None):
    """Não extrair arquivo do usuário. Se pedido, emitir um tar com cabeçalhos novos."""
    paths = []
    seen = set()
    metadata = None
    limited = Bounded(stream, MAX_TAR)
    with tarfile.open(fileobj=limited, mode="r|") as archive:
        for item in archive:
            path = item.name.rstrip("/") if item.isdir() else item.name
            check(len(seen) < 4000 and path not in seen and len(path) <= 700
                  and item.type in (tarfile.REGTYPE, tarfile.AREGTYPE, tarfile.DIRTYPE)
                  and not item.mode & 0o7022 and item.sparse is None
                  and set(item.pax_headers) <= {"path", "mtime", "atime", "ctime"}
                  and 0 <= item.size <= MAX_TAR and (not item.isdir() or item.size == 0),
                  "Pacote com entradas especiais, links, permissões ou tamanho não permitidos.")
            seen.add(path)
            if path in META:
                check(item.isfile() and item.size <= 1024 * 1024 and not item.mode & 0o111)
                if path != ".PKGINFO":
                    continue  # Metadados auxiliares não entram no pacote normalizado.
                content = archive.extractfile(item).read()
                metadata = pkginfo(content, name, version)
                content = "".join(f"{key} = {v}\n" for key, values in metadata.items() for v in values).encode()
                source = io.BytesIO(content)
            else:
                member_allowed(path, name, item.isdir(), bool(item.mode & 0o111))
                source = archive.extractfile(item) if item.isfile() else None
                if item.isfile():
                    paths.append(path)
            if output is not None:
                clean = tarfile.TarInfo(path)
                clean.type = item.type
                clean.mode = 0o755 if item.isdir() or item.mode & 0o111 else 0o644
                clean.size = len(content) if path == ".PKGINFO" else item.size
                output.addfile(clean, source)
    # O leitor de tar pode parar nos blocos finais antes de zstd terminar.
    while limited.read(65536):
        pass
    check(metadata is not None and paths, "O artefato não contém os metadados e arquivos esperados.")
    return tuple(sorted(paths)), tuple(metadata.get("depend", ()))


def inspect_zstd(source, name, version, output=None, uid=None):
    if uid is not None:
        account = pwd.getpwuid(uid)
        opts = {"user": uid, "group": account.pw_gid, "extra_groups": []}
    else:
        opts = {}
    with subprocess.Popen(["/usr/bin/zstd", "-dqc", "--memory=64MB"], stdin=source,
                          stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, cwd="/", env=ENV, **opts) as proc:
        try:
            result = inspect_archive(proc.stdout, name, version, output)
            check(proc.wait() == 0, "Não foi possível descompactar o artefato.")
            return result
        except (OSError, tarfile.TarError, UnicodeError) as error:
            raise Refused("Formato de pacote local inválido.") from error
        finally:
            if proc.poll() is None:
                proc.terminate()


def read_request(stream):
    line = stream.readline(MAX_HEADER + 1)
    check(len(line) <= MAX_HEADER and line.endswith(b"\n"))

    def unique(pairs):
        mapping = dict(pairs)
        check(len(pairs) == len(mapping))
        return mapping

    doc = json.loads(line.decode("utf-8"), object_pairs_hook=unique)
    check(isinstance(doc, dict) and type(doc.get("version")) is int and doc["version"] == 1)
    return doc


def install_aur(doc, stream, uid):
    check(set(doc) == {"version", "name", "pkgver", "sha256", "size"})
    name, version = token(doc["name"]), token(doc["pkgver"], VERSION)
    digest, size = token(doc["sha256"], DIGEST), doc["size"]
    check(type(size) is int and 0 < size <= MAX_PACKAGE)
    with TemporaryDirectory(dir="/var/tmp", prefix="configurador-aur-") as folder:
        with open(Path(folder) / "input.zst", "w+b") as file:
            pending = size
            checksum = sha256()
            while pending:
                block = stream.read(min(65536, pending))
                check(block, "Artefato incompleto.")
                pending -= len(block)
                checksum.update(block)
                file.write(block)
            check(not stream.read(1) and checksum.hexdigest() == digest, "Hash do artefato não corresponde à revisão.")
            file.seek(0)
            path = Path(folder) / "verified.pkg.tar"
            with tarfile.open(path, "w", format=tarfile.PAX_FORMAT) as clean:
                _, deps = inspect_zstd(file, name, version, clean, uid)
        check(not sync_preview(), "Há atualizações pendentes nas bases locais. Atualize o sistema antes de instalar do AUR.")
        installed = {line.split()[0] for line in query("-Q").splitlines()}
        available = preferred_repositories()
        check(name not in installed and name not in available, "Pacote já instalado ou disponível em repositório; gere nova prévia.")
        if deps:
            query("-T", *deps)
        # libalpm pode usar o DownloadUser para copiar um arquivo local. O
        # diretório permanece sob root e é publicado só após validação.
        path.chmod(0o644)
        os.chmod(folder, 0o711)
        confirm_pacman(("-U", "--needed", str(path)), (("local", name, version),), local=True)


LOGIN_CONFIG = Path("/etc/plasmalogin.conf")
LOGIN_STATE = Path("/var/lib/configurador-linux/login")
LOGIN_GROUP = "Greeter][Wallpaper][org.kde.image][General"
MAX_LOGIN_IMAGE = 12 * 1024 * 1024


def _read_owned(path, limit):
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except FileNotFoundError:
        return None
    with os.fdopen(fd, "rb") as file:
        info = os.fstat(fd)
        check(stat.S_ISREG(info.st_mode) and info.st_uid == os.geteuid() and not info.st_mode & 0o022
              and info.st_size <= limit, "Arquivo de login do sistema com dono ou permissões inesperadas.")
        return file.read(limit + 1)


def _publish(path, data):
    temp = path.with_name(path.name + ".configurador-tmp")
    fd = os.open(temp, os.O_CREAT | os.O_EXCL | os.O_WRONLY | os.O_NOFOLLOW, 0o600)
    try:
        with os.fdopen(fd, "wb") as file:
            file.write(data)
            os.fchmod(file.fileno(), 0o644)
            os.fsync(file.fileno())
        os.replace(temp, path)
    finally:
        temp.unlink(missing_ok=True)


def install_login(doc, stream, config=LOGIN_CONFIG, state=LOGIN_STATE):
    """Alterar apenas a imagem do plasmalogin, guardando o arquivo anterior."""
    previous, absent = state / "previous.conf", state / "previous.absent"
    for folder in (state.parent, state):
        folder.mkdir(mode=0o755, exist_ok=True)
        info = folder.lstat()
        check(stat.S_ISDIR(info.st_mode) and info.st_uid == os.geteuid() and not info.st_mode & 0o022,
              "Diretório de estado do login inseguro.")
        folder.chmod(0o755)
    before = _read_owned(config, 256 * 1024)
    if doc.get("action") == "restore":
        check(set(doc) == {"version", "action"} and not stream.read(1))
        if absent.exists():
            config.unlink(missing_ok=True)
        else:
            saved = _read_owned(previous, 256 * 1024)
            check(saved is not None, "Não há configuração de login anterior para restaurar.")
            _publish(config, saved)
        return
    check(set(doc) == {"version", "action", "sha256", "size"} and doc["action"] == "set")
    digest, size = token(doc["sha256"], DIGEST), doc["size"]
    check(type(size) is int and 0 <= size <= MAX_LOGIN_IMAGE)
    data = stream.read(size)
    check(len(data) == size and not stream.read(1) and sha256(data).hexdigest() == digest,
          "Imagem de login não corresponde à revisão.")
    image = None
    if size:
        suffix = (".png" if data.startswith(b"\x89PNG\r\n\x1a\n") else
                  ".jpg" if data.startswith(b"\xff\xd8\xff") else "")
        check(suffix, "Formato de imagem de login não aceito.")
        image = state / (digest + suffix)
    parser = configparser.RawConfigParser(strict=False, delimiters=("=",), default_section="\0")
    parser.optionxform = str
    if before:
        parser.read_string(before.decode("utf-8"))
    if image:
        for section, key, value in (("Greeter", "WallpaperPluginId", "org.kde.image"),
                                    (LOGIN_GROUP, "Image", image.as_uri())):
            if not parser.has_section(section):
                parser.add_section(section)
            parser.set(section, key, value)
    elif parser.has_section(LOGIN_GROUP):
        parser.remove_option(LOGIN_GROUP, "Image")
    buffer = io.StringIO()
    parser.write(buffer, space_around_delimiters=False)
    if before is None:
        previous.unlink(missing_ok=True)
        _publish(absent, b"")
    else:
        absent.unlink(missing_ok=True)
        _publish(previous, before)
    if image:
        _publish(image, data)
    _publish(config, buffer.getvalue().encode("utf-8"))


def publish(path, data):
    temporary = path.with_name("." + path.name + ".configurador")
    temporary.write_bytes(data)
    temporary.chmod(0o644)
    os.replace(temporary, path)


def refresh_mirrors():
    """Escolher os mirrors mais rápidos; falhar aqui nunca impede a instalação.

    Devolve um aviso quando as listas anteriores foram mantidas.
    """
    try:
        previous = {path: path.read_bytes() for path in MIRROR_DIR.glob("*mirrorlist")}
    except OSError:
        return MIRRORS_FAILED
    quiet = {"cwd": "/", "env": ENV, "stdin": subprocess.DEVNULL, "stdout": subprocess.DEVNULL,
             "stderr": subprocess.DEVNULL, "check": True, "timeout": 300}
    try:
        if os.path.exists(RATE_MIRRORS):  # CachyOS: cuida das listas do Arch e do CachyOS
            subprocess.run([RATE_MIRRORS], **quiet)
        else:
            current = MIRROR_DIR / "mirrorlist"
            with TemporaryDirectory() as folder:
                new = Path(folder) / "mirrorlist"
                subprocess.run([REFLECTOR, "--protocol", "https", "--latest", "20", "--sort", "rate",
                                "--download-timeout", "5", "--save", str(new)], **quiet)
                data = new.read_bytes()
            check(re.search(rb"(?m)^Server = https://", data))
            publish(current.with_name("mirrorlist.configurador-backup"), previous[current])
            publish(current, data)
    except (OSError, KeyError, subprocess.SubprocessError, Refused):
        for path, data in previous.items():
            try:
                if path.read_bytes() != data:
                    publish(path, data)
            except OSError:
                pass
        return MIRRORS_FAILED
    return ""


def main():
    try:
        mode = Path(sys.argv[0]).name
        check(os.geteuid() == 0 and len(sys.argv) == 1 and mode in ("install-official", "install-aur", "install-login")
              and Path(sys.argv[0]) == LIBEXEC / mode)
        uid = int(os.environ.get("PKEXEC_UID", "0"))
        check(uid > 0)
        os.umask(0o077)
        doc = read_request(sys.stdin.buffer)
        reply = {"ok": True}
        with lock():
            if mode == "install-official":
                check(set(doc) - {"mirrors"} == {"version", "targets", "expected"}
                      and doc.get("mirrors", False) in (True, False) and not sys.stdin.buffer.read(1))
                targets, expected = official_request(doc["targets"], doc["expected"])
                available = preferred_repositories()
                check(all(available.get(name) == repo for repo, name in (t.split("/") for t in targets)),
                      "O destino prioriza outro repositório ou ele não está disponível; gere nova prévia.")
                check(sync_preview(targets) == expected, "As bases ou o sistema mudaram; gere nova prévia.")
                if doc.get("mirrors"):
                    warning = refresh_mirrors()
                    if warning:
                        reply["warning"] = warning
                confirm_pacman(("-Su", "--needed", *targets), expected)
            elif mode == "install-aur":
                install_aur(doc, sys.stdin.buffer, uid)
            else:
                install_login(doc, sys.stdin.buffer)
    except Refused as error:
        print(json.dumps({"error": str(error)}))
        return 1
    except subprocess.TimeoutExpired:
        print('{"error":"Consulta administrativa ao pacman excedeu o tempo limite."}')
        return 1
    except OSError as error:
        print(json.dumps({"error": f"Serviço administrativo não pôde acessar recursos locais (erro {error.errno})."}))
        return 1
    except (ValueError, KeyError, subprocess.SubprocessError, RecursionError):
        print(json.dumps({"error": "Dados da operação inválidos ou serviço de pacotes indisponível."}))
        return 1
    print(json.dumps(reply))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
