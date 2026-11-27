"""Aceitação do produto em VMs instaladas com Plasma Wayland, nunca no host."""

import argparse
import base64
from hashlib import sha256
import json
import os
from pathlib import Path
import time
from unittest.mock import patch

from PySide6.QtCore import QBuffer, QIODevice
from PySide6.QtGui import QFont, QImage
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QFileDialog

from configurador_linux import adapters, application, services, storage
from configurador_linux.core import LABELS, Selection
from configurador_linux.gui import CHECKED, ROLE, Window
from configurador_linux.kde_apply import Destination


def wait(window):
    deadline = time.monotonic() + 90
    while window.task and time.monotonic() < deadline:
        QTest.qWait(30)
    assert window.task is None


def select(tree, keys):
    for i in range(tree.topLevelItemCount()):
        item = tree.topLevelItem(i)
        if item.data(0, ROLE) in keys:
            item.setCheckState(0, CHECKED)


def fixture(dest, source):
    identity = dest.identity()
    qt = dest.qt()
    current, available = adapters.colors()
    color = next(v for v in ("BreezeDark", "BreezeLight") if v in available and v != current)
    icons = next(v for v in ("breeze", "breeze-dark") if v != qt["icons"])
    font = QFont("Hack", 18).toString()
    image = QImage(40, 40, QImage.Format.Format_RGB32)
    image.fill(0xffae45)
    out = QBuffer()
    out.open(QIODevice.OpenModeFlag.WriteOnly)
    assert image.save(out, "PNG")
    data = bytes(out.data())
    digest = sha256(data).hexdigest()
    env = {k: identity[k] for k in ("distribution", "architecture", "desktop", "session", "plasma")}
    env["distribution"] = source
    return {"schema_version": 1, "environment": env,
            "modules": {"kde": {"colors": color, "icons": icons, "font": font, "wallpaper": digest}},
            "programs": [{"name": "tree", "version": "2.3.2-1", "origin": "repository",
                          "repository": "extra"}],
            "resources": {digest: {"media_type": "image/png", "base64": base64.b64encode(data).decode()}}}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("workspace", type=Path)
    parser.add_argument("--incoming", type=Path)
    args = parser.parse_args()
    assert os.geteuid() != 0
    app = QApplication([])
    dest = Destination(data=args.workspace / "data", state=args.workspace / "state")
    identity = dest.identity()
    distro = identity["distribution"]
    other = "cachyos" if distro == "arch" else "arch"
    preset_path = args.incoming or args.workspace / "test.json"
    if args.incoming is None:
        storage.export(preset_path, fixture(dest, other))
    doc = storage.load(preset_path)
    assert doc["environment"]["distribution"] != distro
    before_file = dest.globals()
    before_wall = dest.wallpaper(dest.qt())
    before_plasma = dest.plasma_file()
    before_qt = dest.qt()
    packages = adapters.query("pacman", "-Q")
    window = Window(destination=dest)
    window.show()
    wait(window)

    def preview(keys):
        with patch.object(QFileDialog, "getOpenFileName", return_value=(str(preset_path), "")):
            window.open_preset()
        wait(window)
        assert window.pages.currentIndex() == window.apply_index, window.statusBar().currentMessage()
        select(window.apply_items, keys)
        window.plan_apply()
        wait(window)
        assert window.pages.currentIndex() == window.decision_index, window.statusBar().currentMessage()
        assert any("Distribuição diferente" in warning for warning in window.proposal.warnings)
        return {item.key: item.status for item in window.proposal.items}

    def run(keys):
        select(window.decisions, keys)
        window.commit_proposal()
        wait(window)
        assert window.pages.currentIndex() == window.result_index, window.statusBar().currentMessage()
        return window.apply_report.toPlainText()

    def restore(identifier, keys, conflict=False):
        window.open_backups()
        wait(window)
        window.backup_ids.setCurrentText(identifier)
        window.plan_restore()
        wait(window)
        assert isinstance(window.proposal, application.Recovery), window.statusBar().currentMessage()
        if conflict:
            assert "kdeglobals" in window.proposal.conflicts
            select(window.decisions, keys)
            window.commit_proposal()
            assert window.task is None and "Confirme separadamente" in window.statusBar().currentMessage()
            window.force_restore.setChecked(True)
        result = run(keys)
        assert result.count("concluído") == len(keys), result

    old_settings = {"colors": adapters.colors()[0], "icons": before_qt["icons"], "font": before_qt["font"]}
    focused_key = next(k for k in old_settings if old_settings[k] != doc["modules"]["kde"].get(k))
    focused = preview({focused_key})
    assert focused[focused_key] == "decisão" and "ignorado" in focused.values(), focused
    assert dest.globals() == before_file and dest.plasma_file() == before_plasma and not dest.backups.list()
    assert "preservada" in run(set()) and not dest.backups.list()
    preview({focused_key})
    result = run({focused_key})
    assert f"{LABELS[focused_key]}: concluído" in result, result
    qt = dest.qt()
    assert all(({**qt, "colors": adapters.colors()[0]})[k] == value
               for k, value in old_settings.items() if k != focused_key)
    assert dest.wallpaper(qt) == before_wall and dest.plasma_file() == before_plasma
    restore(dest.backups.list()[0], {"kdeglobals"})
    assert dest.globals() == before_file

    keys = set(doc["modules"]["kde"])
    statuses = preview(keys)
    changes = {key for key, value in statuses.items() if value == "decisão"}
    assert focused_key in changes and "wallpaper" in changes and "bloqueado" not in statuses.values(), statuses
    earlier = set(dest.backups.list())
    result = run(changes)
    assert result.count("concluído") == len(changes), result
    identifier, = set(dest.backups.list()) - earlier
    changed = dest.globals()
    wallpaper = dest.wallpaper(dest.qt())
    assert wallpaper.image and str(dest.images) in wallpaper.image
    assets = set(dest.images.iterdir())
    statuses = preview(keys)
    assert all(value == "já conforme" for value in statuses.values()), statuses
    earlier = dest.backups.list()
    assert "já conforme" in run(set())
    assert dest.backups.list() == earlier and dest.globals() == changed and set(dest.images.iterdir()) == assets
    assert adapters.query("pacman", "-Q") == packages
    if args.incoming is None:
        # Captura real do destino para transporte à segunda VM. A imagem de
        # teste durante aplicação é privada, então usa-se o recurso já revisado.
        inv = services.discover(dest.qt()["icons"], dest.qt()["font"], 1, "wayland")
        assert inv.environment.distribution == distro
        captured = services.review(inv, Selection(frozenset(keys - {"wallpaper"}), frozenset()))
        captured["modules"]["kde"]["wallpaper"] = doc["modules"]["kde"]["wallpaper"]
        captured["resources"] = doc["resources"]
        storage.export(args.workspace / "outgoing.json", captured)
    adapters.query("kwriteconfig6", "--file", str(dest.config / "kdeglobals"),
                   "--group", "Etapa2Teste", "--key", "Posterior", "preservar")
    restore(identifier, {"kdeglobals", "wallpaper"}, conflict=True)
    assert dest.globals() == before_file
    after_wall = dest.wallpaper(dest.qt())
    assert (after_wall.image, after_wall.digest) == (before_wall.image, before_wall.digest)
    assert adapters.query("pacman", "-Q") == packages
    window.close()
    print(f"{distro}: prévia imutável, seleção parcial, aplicação de {len(changes)} preferências, "
          "reaplicação sem gravação, conflito e restauração confirmados.")
    print(json.dumps({"origin": doc["environment"]["distribution"], "dist": distro}))


if __name__ == "__main__":
    main()
