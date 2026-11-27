"""Exportação privada de um único arquivo novo; nunca substitui o original."""

import json
import os
from pathlib import Path
from secrets import token_hex

from .presets import parse, validate
from .security import MAX_JSON, Invalid, directory, read_regular


def load(path):
    return parse(read_regular(Path(path), MAX_JSON))


def export(path, preset):
    path = Path(path)
    if path.suffix != ".json":
        raise Invalid("Escolha um nome novo com extensão .json.")
    data = (json.dumps(validate(preset), ensure_ascii=False, indent=2) + "\n").encode()
    if len(data) > MAX_JSON:
        raise Invalid("Preset acima do limite.")
    with directory(path.parent) as parent:
        tmp = ".captura-" + token_hex(16)
        fd = os.open(tmp, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600, dir_fd=parent)
        try:
            with os.fdopen(fd, "wb") as file:
                file.write(data)
                file.flush()
                os.fsync(file.fileno())
            os.link(tmp, path.name, src_dir_fd=parent, dst_dir_fd=parent, follow_symlinks=False)
        finally:
            os.unlink(tmp, dir_fd=parent)
