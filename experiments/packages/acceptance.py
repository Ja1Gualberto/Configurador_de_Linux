"""Aceitação da primeira versão, com PolicyKit real em VM descartável."""

import argparse
import os
from pathlib import Path
import time
from unittest.mock import patch

from PySide6.QtCore import Qt
from PySide6.QtGui import QFont
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QFileDialog

from configurador_linux import adapters, storage
from configurador_linux.gui import CHECKED, ROLE, Window

OFFICIAL = ("package", "cowsay")
AUR = ("package", "otf-commit-mono")


def wait(window):
    deadline = time.monotonic() + 300
    while window.task and time.monotonic() < deadline:
        QTest.qWait(35)
    if window.task:
        # Não interromper pacman se já estiver em execução.
        window.task.wait()
    assert window.task is None, "Tempo esgotado na prova."


def mark(tree, keys):
    for i in range(tree.topLevelItemCount()):
        item = tree.topLevelItem(i)
        if item.data(0, ROLE) in keys:
            item.setCheckState(0, CHECKED)


def fixture(window):
    return {"schema_version": 1, "environment": {k: v for k, v in window.destination.identity().items()
            if k in ("distribution", "architecture", "desktop", "session", "plasma")},
            "modules": {"kde": {"font": QFont("Hack", 18).toString()}},
            "programs": [{"name": OFFICIAL[1], "version": "3.8.4-1", "origin": "repository",
                          "repository": "extra"},
                         {"name": AUR[1], "version": "1.142-1", "origin": "aur-user-confirmed",
                          "repository": None}], "resources": {}}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("workspace", type=Path)
    parser.add_argument("--input", type=Path)
    args = parser.parse_args()
    assert os.geteuid() != 0
    app = QApplication([])
    assert app.platformName() == "wayland"
    window = Window()
    window.show()
    wait(window)
    assert window.inventory.environment.supported
    distro = window.inventory.environment.distribution
    flow = window.packages
    assert OFFICIAL[1] not in window.inventory.packages and AUR[1] not in window.inventory.packages
    path = args.input or args.workspace / "test.json"
    if args.input is None:
        storage.export(path, fixture(window))
    with patch.object(QFileDialog, "getOpenFileName", return_value=(str(path), "")):
        window.open_preset()
    wait(window)
    assert window.pages.currentIndex() == window.apply_index
    mark(window.apply_items, {"font", OFFICIAL, AUR})
    before = window.destination.globals()
    window.plan_apply()
    wait(window)
    assert window.pages.currentIndex() == flow.index
    assert not flow.next_btn.isEnabled() and not flow.install_official_btn.isEnabled()
    assert flow.plan.transaction, flow.summary.toPlainText()
    assert window.destination.globals() == before, "kdeglobals mudou enquanto a prévia era gerada."
    assert [item.status for item in flow.plan.items] == ["oficial", "aur"], flow.summary.toPlainText()

    print("PolicyKit: ação de instalação oficial; autorize agora.", flush=True)
    flow.allow_official.click()
    flow.install_official_btn.click()
    wait(window)
    assert flow.records[OFFICIAL[1]].status == "concluído" and not flow.errors, flow.summary.toPlainText()
    assert not flow.next_btn.isEnabled()

    flow.fetch_btn.click()
    wait(window)
    assert window.pages.currentIndex() == flow.recipe_index, window.statusBar().currentMessage()
    assert not flow.build_btn.isEnabled() and "PKGBUILD" in flow.recipe_text.toPlainText()
    flow.allow_build.click()
    flow.build_btn.click()
    wait(window)
    assert window.pages.currentIndex() == flow.artifact_index, window.statusBar().currentMessage()
    assert not flow.install_aur_btn.isEnabled()
    assert flow.artifact.paths and flow.artifact.digest
    print("PolicyKit: ação de instalação do artefato AUR; autorize agora.", flush=True)
    flow.allow_aur.click()
    flow.install_aur_btn.click()
    wait(window)
    assert flow.records[AUR[1]].status == "concluído" and not flow.errors, flow.summary.toPlainText()
    assert flow.next_btn.isEnabled() and window.destination.globals() == before
    flow.next_btn.click()
    wait(window)
    mark(window.decisions, {"font"})
    window.commit_proposal()
    wait(window)
    report = window.apply_report.toPlainText()
    assert "Fonte geral: concluído" in report
    backup = next(line.removeprefix("Backup privado: ") for line in report.splitlines()
                  if line.startswith("Backup privado: "))

    # Capturar da instalação real com confirmação de procedência da prova.
    window.scan()
    wait(window)
    for item in window.items():
        group, key = item.data(0, ROLE)
        if (group, key) in (("kde", "font"), OFFICIAL, AUR):
            item.setCheckState(0, CHECKED)
        if (group, key) == AUR:
            item.setCheckState(3, Qt.CheckState.Checked)
    window.review()
    assert window.preset["modules"]["kde"]["font"] == QFont("Hack", 18).toString()
    assert {item["origin"] for item in window.preset["programs"]} == {"repository", "aur-user-confirmed"}
    exported = args.workspace / "captured.json"
    window.consent.click()
    with patch.object(QFileDialog, "getSaveFileName", return_value=(str(exported), "")):
        window.save.click()
    wait(window)
    assert storage.load(exported) == window.preset

    with patch.object(QFileDialog, "getOpenFileName", return_value=(str(exported), "")):
        window.open_preset()
    wait(window)
    mark(window.apply_items, {OFFICIAL, AUR, "font"})
    window.plan_apply()
    wait(window)
    assert all(item.status == "já conforme" for item in flow.records.values()) and not flow.plan.transaction
    assert flow.next_btn.isEnabled()
    flow.next_btn.click()
    wait(window)
    assert next(change for change in window.proposal.items if change.key == "font").status == "já conforme"
    window.open_backups()
    wait(window)
    window.backup_ids.setCurrentText(Path(backup).stem)
    window.plan_restore()
    wait(window)
    mark(window.decisions, {"kdeglobals"})
    window.commit_proposal()
    wait(window)
    assert window.destination.globals() == before
    assert adapters.query("pacman", "-Q", OFFICIAL[1], AUR[1])
    print(f"{distro}: pacote nativo, pacman, yay/AUR, captura, aplicação, reaplicação e recuperação verificados.",
          flush=True)
    window.close()


if __name__ == "__main__":
    main()
