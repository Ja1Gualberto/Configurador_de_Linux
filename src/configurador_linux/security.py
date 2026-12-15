"""Fronteiras de leitura e campos públicos permitidos."""

from contextlib import contextmanager
import os
from pathlib import Path
import re
import stat


class Invalid(ValueError):
    """Mensagem pública, nunca inclui o valor rejeitado."""


SECRET = re.compile(r"-----BEGIN|(?:gh[pousr]_|github_pat_|glpat-|sk-(?:live-|proj-)?|AKIA)"
                    r"[A-Za-z0-9_-]{12,}|eyJ[\w-]{8,}\.eyJ[\w-]+\.|pypi-[\w-]{16,}|"
                    r"ssh-(?:rsa|ed25519)\s+|(?:passw(?:or)?d|senha|token|secret|cookie)"
                    r"\s*[:=]|[^\s@]+@[^\s@]+\.[^\s@]+", re.I)
NAME = r"[a-z0-9][a-z0-9@._+-]{0,159}"
PROFILE = r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}"
VERSION = r"[A-Za-z0-9][A-Za-z0-9.+_:~-]{0,127}"
THEME = r"[\w][\w .+-]{0,127}"
FONT = r"[\w][\w .+-]{0,95}(?:,[\w .+-]{0,64}){9,24}"
MAX_IMAGE = 12 * 1024 * 1024
MAX_JSON = 20 * 1024 * 1024


def text(value, pattern):
    if (not isinstance(value, str) or len(value) > 512 or SECRET.search(value)
            or not re.fullmatch(pattern, value) or not value.isprintable()):
        raise Invalid("Campo suspeito ou formato não suportado.")
    return value


def relative_json_path(value):
    if (not isinstance(value, str) or not value or len(value) > 256 or SECRET.search(value)
            or not value.isprintable() or value.startswith("/") or "\\" in value or not value.endswith(".json")):
        raise Invalid("Caminho relativo de preset inválido.")
    parts = value.split("/")
    if any(part in ("", ".", "..") or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,127}", part) for part in parts):
        raise Invalid("Caminho relativo de preset inválido.")
    return value


@contextmanager
def directory(path):
    """Fixar cada diretório por descritor sem seguir symlinks."""
    path = Path(path)
    if not path.is_absolute() or ".." in path.parts:
        raise Invalid("O caminho deve ser absoluto e sem travessia.")
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    fd = os.open("/", flags)
    try:
        for part in path.parts[1:]:
            child = os.open(part, flags, dir_fd=fd)
            os.close(fd)
            fd = child
        yield fd
    finally:
        os.close(fd)


def read_regular(path, limit):
    with directory(path.parent) as parent:
        fd = os.open(path.name, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW, dir_fd=parent)
        with os.fdopen(fd, "rb") as file:
            info = os.fstat(fd)
            if not stat.S_ISREG(info.st_mode) or info.st_size > limit:
                raise Invalid("Arquivo especial ou acima do limite.")
            data = file.read(limit + 1)
            if len(data) > limit:
                raise Invalid("Arquivo acima do limite.")
            return data
