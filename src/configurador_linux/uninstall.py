"""Remoção do próprio programa, com ou sem as dependências que só ele usa."""

import os
import re
import subprocess

from .security import Invalid

PACKAGE = "configurador-linux"
NAME = re.compile(r"[A-Za-z0-9@_+][A-Za-z0-9@._+-]*")


def _pacman(*args):
    return subprocess.run(["/usr/bin/pacman", *args], stdin=subprocess.DEVNULL, capture_output=True, text=True,
                          timeout=60, env={**os.environ, "LC_ALL": "C"})


def installed():
    return _pacman("-Q", PACKAGE).returncode == 0


def dependencies():
    """Dependências que vieram com o programa e que nenhum outro pacote instalado exige."""
    result = _pacman("-Rs", "--print", "--print-format", "%n", PACKAGE)
    names = result.stdout.split()
    if result.returncode or PACKAGE not in names or not all(NAME.fullmatch(name) for name in names):
        raise Invalid("O pacman não conseguiu preparar a remoção.")
    return sorted(set(names) - {PACKAGE})


def remove(names):
    """Remover exatamente o que foi confirmado; -R recusa pacotes que outro passou a exigir."""
    if not all(NAME.fullmatch(name) for name in names):
        raise Invalid("Nome de pacote inválido.")
    result = subprocess.run(["/usr/bin/pkexec", "--disable-internal-agent", "/usr/bin/pacman", "-R", "--noconfirm",
                             "--", PACKAGE, *names], stdin=subprocess.DEVNULL, capture_output=True, text=True)
    if result.returncode in (126, 127):
        raise Invalid("Autorização cancelada. Nada foi desinstalado.")
    if result.returncode:
        lines = result.stderr.strip().splitlines()
        raise Invalid("O pacman não desinstalou o programa" + (f": {lines[-1]}" if lines else "."))
