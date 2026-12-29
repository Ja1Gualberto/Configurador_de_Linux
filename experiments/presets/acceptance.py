"""Aceitação da etapa 4 em VM descartável com Plasma Wayland, nunca no host.

Uso: python acceptance.py <diretório novo>
Com --program NOME --version VERSÃO, instala pelo terminal um pacote ausente
do convidado, do repositório prioritário (--repository, padrão `extra`) (exige o pacote nativo e autorização no agente KDE).
"""

import argparse
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import time
from unittest.mock import patch

from PySide6.QtGui import QFont
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QFileDialog

from configurador_linux import adapters, storage
from configurador_linux.gui import CHECKED, ROLE, Window
from configurador_linux.kde_apply import Destination

PREFS = ("colors", "icons", "font")


def cli(*args, ok=True):
    result = subprocess.run([sys.executable, "-m", "configurador_linux", *map(str, args)],
                            stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=600)
    text = result.stdout + result.stderr
    assert (result.returncode == 0) == ok, f"{args}: código {result.returncode}\n{text}"
    return text


def effective(dest):
    qt = dest.qt()
    return {"colors": adapters.colors()[0], "icons": qt["icons"], "font": qt["font"]}


def write_settings(dest, values):
    subprocess.run(["plasma-apply-colorscheme", values["colors"]], check=True, stdout=subprocess.DEVNULL)
    for group, key, name in (("Icons", "Theme", "icons"), ("General", "font", "font")):
        subprocess.run(["kwriteconfig6", "--notify", "--file", str(dest.config / "kdeglobals"),
                        "--group", group, "--key", key, values[name]], check=True)


def install_program(work, name, version, repository):
    dest = Destination()
    base = work / "program-base.json"
    cli("capture", "-o", base, "--profile", "prova", "--pref", "colors", "--yes")
    doc = storage.load(base)
    doc["modules"] = {"kde": {}}
    doc["programs"] = [{"name": name, "version": version, "origin": "repository", "repository": repository}]
    preset = work / "program.json"
    storage.export(preset, doc)
    before = dest.globals()
    assert name not in {line.split()[0] for line in adapters.query("pacman", "-Q").splitlines()}
    assert "oficial" in cli("plan", preset, "--program", name)
    assert "Confirmação explícita" in cli("apply", preset, "--program", name, ok=False)
    output = cli("apply", preset, "--program", name, "--allow-official")
    assert f"Resultado programa {name}: concluído" in output, output
    assert "já conforme" in cli("plan", preset, "--program", name)
    assert dest.globals() == before
    print(f"programa {name}: prévia, recusa sem autorização, instalação e reconferência pelo terminal")


def flows(work):
    dest = Destination()
    identity = dest.identity()
    original_file = dest.globals()
    original = effective(dest)
    _, schemes = adapters.colors()
    other = {
        "colors": next(v for v in ("BreezeDark", "BreezeLight") if v in schemes and v != original["colors"]),
        "icons": next(v for v in ("breeze", "breeze-dark") if v != original["icons"]),
        "font": QFont("Hack", 14).toString(),
    }
    repo = work / "presets"
    repo.mkdir()
    base, variant = repo / "base.json", repo / "variant.json"
    prefs = [flag for key in PREFS for flag in ("--pref", key)]

    # Captura real: base no estado original e variação em outro estado.
    cli("capture", "-o", base, "--profile", "base", *prefs, "--yes")
    write_settings(dest, other)
    cli("capture", "-o", variant, "--profile", "variante", "--base", "base.json",
        "--pref", "colors", "--pref", "icons", "--yes")
    dest.restore_globals(dest.globals(), original_file)
    assert dest.globals() == original_file and effective(dest) == original, effective(dest)

    summary = cli("resolve", variant)
    assert other["colors"] in summary and "substituiu" in summary and original["font"] in summary, summary
    assert "variant.json" in summary or "variante" in summary, summary

    # Ciclo e link simbólico são recusados sem tocar no destino.
    loop = json.loads(variant.read_text())
    loop["base"] = "loop.json"
    (repo / "loop.json").write_text(json.dumps(loop))
    cli("resolve", repo / "loop.json", ok=False)
    (repo / "link.json").symlink_to("base.json")
    loop["base"] = "link.json"
    (repo / "linked.json").write_text(json.dumps(loop))
    cli("resolve", repo / "linked.json", ok=False)
    for name in ("loop.json", "linked.json", "link.json"):
        (repo / name).unlink()
    print("perfis: captura real, composição base -> variação, ciclo e link recusados")

    # Prévia, aplicação e reaplicação pelo terminal.
    backups = dest.backups.list()
    plan = cli("plan", variant, "--all-prefs")
    assert plan.count("decisão") == 2 and dest.globals() == original_file and dest.backups.list() == backups, plan
    cli("apply", variant, "--all-prefs", ok=False)
    assert dest.globals() == original_file and dest.backups.list() == backups
    output = cli("apply", variant, "--all-prefs", "--yes")
    identifier, = set(dest.backups.list()) - set(backups)
    assert effective(dest) == {**original, "colors": other["colors"], "icons": other["icons"]}, output
    changed = dest.globals()
    assert "Nenhuma mudança pendente" in cli("apply", variant, "--all-prefs", "--yes")
    assert dest.globals() == changed and len(dest.backups.list()) == len(backups) + 1
    print("terminal: prévia imutável, aplicação verificada e reaplicação sem gravação")

    # Git real: sem identidade o commit falha; com identidade local, registra só o preset.
    subprocess.run(["git", "init", "-q", str(repo)], check=True)
    cli("commit-git", variant, "-m", "sem identidade", "--yes", ok=False)
    subprocess.run(["git", "-C", str(repo), "reset", "-q"], check=True)
    for key, value in (("user.name", "Prova"), ("user.email", "prova@localhost")):
        subprocess.run(["git", "-C", str(repo), "config", key, value], check=True)
    cli("commit-git", base, "-m", "test: base", "--yes")
    cli("commit-git", variant, "-m", "test: variante", "--yes")
    (repo / "alheio.txt").write_text("x\n")
    subprocess.run(["git", "-C", str(repo), "add", "alheio.txt"], check=True)

    # CA-09: recaptura revisável do estado atual.
    write_settings(dest, {**other, "font": QFont("Hack", 16).toString()})
    saved = variant.read_bytes()
    diff = cli("recapture", variant, "--pref", "font", ok=False)
    assert "Diferenças" in diff and "Hack,16" in diff and variant.read_bytes() == saved, diff
    cli("recapture", variant, "--pref", "font", "--yes")
    updated = storage.load(variant)
    assert updated["base"] == "base.json" and updated["modules"]["kde"]["font"].startswith("Hack,16")
    assert variant.stat().st_mode & 0o777 == 0o600
    assert "Hack,16" in cli("compare-git", variant, "HEAD")
    cli("commit-git", variant, "-m", "test: recaptura", "--yes", ok=False)
    subprocess.run(["git", "-C", str(repo), "reset", "-q", "alheio.txt"], check=True)
    cli("commit-git", variant, "-m", "test: recaptura", "--yes")
    assert len(cli("history", variant).splitlines()) == 2
    assert "Hack,16" in cli("compare-git", variant, "HEAD~1", "HEAD")
    assert "Hack,16" in cli("diff", base, variant, "--effective")
    print("recaptura, atualização, histórico e comparação em Git real confirmados")

    # Restauração pelo terminal: o arquivo mudou depois, então exige confirmação.
    cli("restore", identifier, "--yes", ok=False)
    cli("restore", identifier, "--replace-conflicts", "--yes")
    assert dest.globals() == original_file and effective(dest) == original
    print("terminal: conflito recusado e restauração byte a byte confirmada")

    gui(dest, variant, original_file, original, identity)


def gui(dest, variant, original_file, original, identity):
    app = QApplication.instance() or QApplication([])
    window = Window(destination=dest)
    window.show()

    def wait():
        deadline = time.monotonic() + 90
        QTest.qWait(30)
        while window.task and time.monotonic() < deadline:
            QTest.qWait(30)
        assert window.task is None

    def choose(method):
        with patch.object(QFileDialog, "getOpenFileName", return_value=(str(variant), "")):
            method()
        wait()

    def check(tree, keys):
        for i in range(tree.topLevelItemCount()):
            if tree.topLevelItem(i).data(0, ROLE) in keys:
                tree.topLevelItem(i).setCheckState(0, CHECKED)

    wait()
    assert window.inventory.environment.distribution == identity["distribution"]

    # Equivalência GUI/terminal: mesmo preset efetivo e mesmos estados na prévia.
    choose(window.open_preset)
    assert window.pages.currentIndex() == window.apply_index, window.statusBar().currentMessage()
    assert "substituiu" in window.effective_summary.toPlainText()
    check(window.apply_items, PREFS)
    window.plan_apply()
    wait()
    statuses = {item.key: item.status for item in window.proposal.items}
    terminal = cli("plan", variant, "--all-prefs")
    for status in set(statuses.values()):
        assert list(statuses.values()).count(status) == terminal.count(f": {status} ("), (statuses, terminal)
    check(window.decisions, {k for k, v in statuses.items() if v == "decisão"})
    backups = set(dest.backups.list())
    window.commit_proposal()
    wait()
    assert "concluído" in window.apply_report.toPlainText() and "falhou" not in window.apply_report.toPlainText()
    identifier, = set(dest.backups.list()) - backups
    print(f"GUI: preset composto, prévia equivalente ao terminal e aplicação ({statuses})")

    # Recaptura pela GUI, atualizando o arquivo original.
    window.scan()
    wait()
    write_settings(dest, {**effective(dest), "font": QFont("Hack", 12).toString()})
    window.scan()
    wait()
    choose(window.open_recapture)
    assert window.pages.currentIndex() == 1, window.statusBar().currentMessage()
    window.review()
    assert window.pages.currentIndex() == 2, window.statusBar().currentMessage()
    assert "Hack,12" in window.preview.toPlainText() and not window.update_btn.isEnabled()
    window.consent.setChecked(True)
    window.update_btn.click()
    wait()
    assert storage.load(variant)["modules"]["kde"]["font"].startswith("Hack,12")

    # Histórico e commit explícito pela GUI.
    choose(window.open_history)
    revisions = window.history_rev_a.count()
    assert window.pages.currentIndex() == window.history_index and revisions == 2
    window.compare_btn.click()
    wait()
    assert "Hack" in window.history_diff.toPlainText()
    window.commit_message.setText("test: recaptura pela GUI")
    assert not window.git_commit_btn.isEnabled()
    window.git_commit_consent.setChecked(True)
    window.git_commit_btn.click()
    deadline = time.monotonic() + 30
    while window.history_rev_a.count() != revisions + 1 and time.monotonic() < deadline:
        QTest.qWait(50)
    wait()
    assert window.history_rev_a.count() == revisions + 1
    print("GUI: recaptura, atualização, histórico e commit local confirmados")

    cli("restore", identifier, "--replace-conflicts", "--yes")
    assert dest.globals() == original_file and effective(dest) == original
    window.close()
    app.processEvents()
    print(f"{identity['distribution']}: etapa 4 aprovada; kdeglobals devolvido ao estado inicial")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("workspace", type=Path)
    parser.add_argument("--program")
    parser.add_argument("--version")
    parser.add_argument("--repository", default="extra")
    args = parser.parse_args()
    assert os.geteuid() != 0
    args.workspace.mkdir(mode=0o700)
    if args.program:
        install_program(args.workspace, args.program, args.version, args.repository)
    else:
        flows(args.workspace)


if __name__ == "__main__":
    main()
