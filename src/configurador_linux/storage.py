"""Exportação privada e atualização controlada de presets; nunca segue symlinks."""

import json
import os
from pathlib import Path
from secrets import token_hex

from . import local_state, profiles
from .presets import parse, validate
from .security import MAX_JSON, Invalid, directory, read_regular


def load_raw(path):
    path = Path(path)
    raw = read_regular(path, MAX_JSON)
    return parse(raw), raw


def load(path):
    doc, _ = load_raw(path)
    return doc


def load_resolved(path):
    path = Path(path)
    return profiles.resolve(load(path), path=path, loader=load)


def _encode(preset):
    data = (json.dumps(validate(preset), ensure_ascii=False, indent=2) + "\n").encode()
    if len(data) > MAX_JSON:
        raise Invalid("Preset acima do limite.")
    return data


def export(path, preset):
    path = Path(path)
    if path.suffix != ".json":
        raise Invalid("Escolha um nome novo com extensão .json.")
    data = _encode(preset)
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


def update(path, expected_bytes, preset):
    """Substitui explicitamente um preset existente após verificar ausência de edição concorrente."""
    path = Path(path)
    if path.suffix != ".json":
        raise Invalid("O preset deve ter extensão .json.")
    if expected_bytes is None:
        raise Invalid("Atualização exige estado anterior lido do arquivo.")
    data = _encode(preset)
    current = local_state.read(path, MAX_JSON)
    if current is None or current.data != expected_bytes:
        raise Invalid("O arquivo do preset mudou desde a revisão. Recarregue antes de atualizar.")
    local_state.replace(path, current, local_state.File(data, 0o600), MAX_JSON)
