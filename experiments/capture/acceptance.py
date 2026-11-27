"""Prova da etapa 1 em uma VM instalada e com sessão KDE de laboratório ativa."""

import argparse
from hashlib import sha256
import os
from pathlib import Path
import subprocess
import tempfile
import time
from unittest.mock import patch

from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QFileDialog

from configurador_linux.gui import CHECKED, ROLE, Window
from configurador_linux.storage import load


def fingerprint():
    base = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config"))
    paths = [base / name for name in ("kdeglobals", "plasma-org.kde.plasma.desktop-appletsrc")]
    return ([sha256(p.read_bytes()).digest() if p.exists() else None for p in paths],
            sha256(subprocess.check_output(["pacman", "-Q"])).digest())


def wait(window):
    deadline = time.monotonic() + 90
    while window.task is not None:
        if time.monotonic() > deadline:
            raise RuntimeError("Tempo esgotado.")
        QTest.qWait(30)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("distribution", choices=["arch", "cachyos"])
    distro = parser.parse_args().distribution
    assert os.geteuid() != 0
    app = QApplication([])
    assert app.platformName() == "wayland"
    before = fingerprint()
    window = Window()
    window.show()
    wait(window)
    env = window.inventory.environment
    assert env.distribution == distro and env.supported
    official = next(p.name for p in window.inventory.packages.values() if p.origin == "repository")
    window.select.click()
    assert window.pages.currentIndex() == 1
    for item in window.items():
        group, key = item.data(0, ROLE)
        if group == "kde" or key in (official, "otf-commit-mono"):
            item.setCheckState(0, CHECKED)
        if group == "package" and key == "otf-commit-mono":
            assert window.inventory.packages[key].origin == "external"
            item.setCheckState(3, CHECKED)  # Construído do AUR na etapa 0 desta VM.
    window.review()
    assert window.pages.currentIndex() == 2 and not window.save.isEnabled()
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "preset.json"
        window.consent.click()
        with patch.object(QFileDialog, "getSaveFileName", return_value=(str(path), "")):
            window.save.click()
        wait(window)
        preset = load(path)
        assert set(preset["modules"]["kde"]) == {"colors", "icons", "font", "wallpaper"}
        assert {p["name"]: p["origin"] for p in preset["programs"]} == {
            official: "repository", "otf-commit-mono": "aur-user-confirmed"}
        assert preset == window.preset
        assert env.home not in path.read_text() and path.stat().st_mode & 0o777 == 0o600
        print(f"{distro}: Plasma {env.plasma}, {len(window.inventory.packages)} pacotes inventariados, "
              f"4 preferências, 2 programas, {len(preset['resources'])} recurso(s) exportado(s).")
    window.close()
    assert fingerprint() == before
    print("Configurações KDE e inventário pacman inalterados.")


if __name__ == "__main__":
    main()
