"""Testes de interface CLI e fluxos da Etapa 4 na GUI (perfis, recaptura e histórico Git)."""

import io
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import time
import unittest
from unittest.mock import patch

from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QFileDialog

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from configurador_linux import cli, git_history, local_state, storage
from configurador_linux.core import Environment, Inventory, Package
from configurador_linux.gui import CHECKED, Window
from test_apply import FakeDestination


def fake_inventory(colors="BreezeLight"):
    env = Environment("arch", "x86_64", "KDE", "wayland", "pessoa", "/home/pessoa",
                      {"pacman": True, "yay": False, "busctl": True, "plasma-apply-colorscheme": True},
                      "6.8.3-1")
    return Inventory(
        env,
        {"colors": colors, "icons": "breeze"},
        {"tree": Package("tree", "2.3.2-1", "repository", "extra"),
         "localtool": Package("localtool", "1.0-1", "external", None)},
    )


def run_cli(argv, *, discover=None, destination=None, stdin_text=""):
    out, err = io.StringIO(), io.StringIO()
    code = cli.main(
        argv,
        discover=discover or (lambda *_: fake_inventory()),
        destination=destination,
        stdin=io.StringIO(stdin_text),
        stdout=out,
        stderr=err,
    )
    return code, out.getvalue(), err.getvalue()


class CliParityTests(unittest.TestCase):
    def test_diagnose_capture_resolve_recapture_diff_and_git(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            dest = FakeDestination(root / "dest")

            code, out, err = run_cli(["diagnose", "--list-packages"], destination=dest)
            self.assertEqual(code, 0, err)
            self.assertIn("arch / x86_64", out)
            self.assertIn("[pkg] tree 2.3.2-1", out)

            base_path = root / "base.json"
            # Sem --yes e sem TTY deve recusar gravação
            code, _, err = run_cli(["capture", "-o", str(base_path), "--pref", "colors"], destination=dest)
            self.assertEqual(code, 1)
            self.assertFalse(base_path.exists())

            code, out, err = run_cli(
                ["capture", "-o", str(base_path), "--pref", "colors", "--pref", "icons",
                 "--profile", "base", "--yes"],
                destination=dest,
            )
            self.assertEqual(code, 0, err)
            self.assertTrue(base_path.is_file())

            var_path = root / "trabalho.json"
            code, out, err = run_cli(
                ["capture", "-o", str(var_path), "--pref", "colors",
                 "--profile", "trabalho", "--base", "base.json", "--remove-pref", "icons", "--yes"],
                discover=lambda *_: fake_inventory(colors="BreezeDark"),
                destination=dest,
            )
            self.assertEqual(code, 0, err)

            code, out, err = run_cli(["resolve", str(var_path)], destination=dest)
            self.assertEqual(code, 0, err)
            self.assertIn("base.json -> trabalho.json", out)
            self.assertIn("BreezeDark", out)
            self.assertIn("Preferência removida: Tema de ícones", out)

            # Git explícito: init + commit + recapture + compare-git
            code, out, err = run_cli(["commit-git", str(base_path), "-m", "chore(presets): base inicial",
                                      "--init", "--yes"], destination=dest)
            self.assertEqual(code, 0, err)
            subprocess.run(["git", "config", "user.name", "Teste"], cwd=root, check=True)
            subprocess.run(["git", "config", "user.email", "t@example.invalid"], cwd=root, check=True)

            code, out, err = run_cli(
                ["recapture", str(base_path), "--yes"],
                discover=lambda *_: fake_inventory(colors="BreezeDark"),
                destination=dest,
            )
            self.assertEqual(code, 0, err)
            self.assertIn("BreezeLight -> BreezeDark", out)
            self.assertEqual(storage.load(base_path)["modules"]["kde"]["colors"], "BreezeDark")

            code, hist_out, err = run_cli(["history", str(base_path)], destination=dest)
            self.assertEqual(code, 0, err)
            first_rev = hist_out.splitlines()[0].split()[0]

            code, cmp_out, err = run_cli(["compare-git", str(base_path), first_rev], destination=dest)
            self.assertEqual(code, 0, err)
            self.assertIn("BreezeLight -> BreezeDark", cmp_out)

    def test_plan_apply_backups_and_restore_parity(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "dest").mkdir()
            dest = FakeDestination(root / "dest")
            local_state.replace(dest.path, None, local_state.File(b"colors=Light\n", 0o600))
            dest.allowed.add("BreezeDark")
            preset_path = root / "app.json"
            storage.export(preset_path, {
                "schema_version": 1,
                "environment": {"distribution": "arch", "architecture": "x86_64", "desktop": "KDE",
                                "session": "wayland", "plasma": "6.8.3-1"},
                "modules": {"kde": {"colors": "BreezeDark"}},
                "programs": [],
                "resources": {},
            })

            code, out, err = run_cli(["plan", str(preset_path), "--all-prefs"], destination=dest)
            self.assertEqual(code, 0, err)
            self.assertIn("decisão (Light -> BreezeDark)", out)
            self.assertFalse(dest.writes)

            code, out, err = run_cli(["apply", str(preset_path), "--all-prefs", "--yes"], destination=dest)
            self.assertEqual(code, 0, err)
            self.assertIn("Esquema de cores: concluído", out)
            self.assertEqual(len(dest.writes), 1)

            code, bkp_out, err = run_cli(["backups"], destination=dest)
            self.assertEqual(code, 0, err)
            backup_id = bkp_out.splitlines()[-1].strip()

            code, out, err = run_cli(["restore", backup_id, "--yes"], destination=dest)
            self.assertEqual(code, 0, err)
            self.assertIn("kdeglobals: concluído", out)
            self.assertEqual(dest.globals().data, b"colors=Light\n")


class GuiStage4Tests(unittest.TestCase):
    def _wait(self, window):
        deadline = time.monotonic() + 5
        while window.task and time.monotonic() < deadline:
            QTest.qWait(10)
        self.assertIsNone(window.task)

    def test_gui_effective_profile_recapture_and_git_history(self):
        with patch.dict(os.environ, {"QT_QPA_PLATFORM": "offscreen"}), TemporaryDirectory() as tmp:
            root = Path(tmp)
            dest = FakeDestination(root / "dest")
            dest.allowed.add("BreezeDark")
            base = {
                "schema_version": 2, "profile": "base", "base": None,
                "environment": {"distribution": "arch", "architecture": "x86_64", "desktop": "KDE",
                                "session": "wayland", "plasma": "6.8.3-1"},
                "modules": {"kde": {"colors": "BreezeLight", "icons": "breeze"}},
                "programs": [], "resources": {},
                "removals": {"kde": [], "programs": []},
            }
            var = {**base, "profile": "noite", "base": "base.json",
                   "modules": {"kde": {"colors": "BreezeDark"}},
                   "removals": {"kde": ["icons"], "programs": []}}
            storage.export(root / "base.json", base)
            var_path = root / "noite.json"
            storage.export(var_path, var)

            subprocess.run(["git", "init"], cwd=root, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            subprocess.run(["git", "config", "user.name", "Teste"], cwd=root, check=True)
            subprocess.run(["git", "config", "user.email", "t@example.invalid"], cwd=root, check=True)
            git_history.commit_preset(var_path, "feat(presets): adiciona perfil noite")

            app = QApplication.instance() or QApplication([])
            current_inv = [fake_inventory(colors="BreezeLight")]
            window = Window(discover=lambda *_: current_inv[0], destination=dest)
            try:
                self._wait(window)

                # Importar v2 e conferir preset efetivo
                with patch.object(QFileDialog, "getOpenFileName", return_value=(str(var_path), "")):
                    window.open_preset()
                self._wait(window)
                self.assertEqual(window.pages.currentIndex(), window.apply_index)
                self.assertIn("base.json -> noite.json", window.effective_summary.toPlainText())
                self.assertEqual(window.apply_items.topLevelItemCount(), 1)
                self.assertIn("noite.json (substituiu base.json)", window.apply_items.topLevelItem(0).text(2))

                # Recaptura explícita na GUI
                current_inv[0] = fake_inventory(colors="BreezeDark")
                window.scan()
                self._wait(window)
                simple = root / "simples.json"
                storage.export(simple, {
                    "schema_version": 1,
                    "environment": base["environment"],
                    "modules": {"kde": {"colors": "BreezeLight"}},
                    "programs": [], "resources": {},
                })
                with patch.object(QFileDialog, "getOpenFileName", return_value=(str(simple), "")):
                    window.open_recapture()
                self._wait(window)
                window.review()
                self.assertIn("BreezeLight -> BreezeDark", window.preview.toPlainText())
                self.assertFalse(window.update_btn.isHidden())
                self.assertFalse(window.update_btn.isEnabled())
                window.consent.click()
                self.assertTrue(window.update_btn.isEnabled())
                window.update_btn.click()
                self._wait(window)
                self.assertEqual(storage.load(simple)["modules"]["kde"]["colors"], "BreezeDark")

                # Histórico Git na GUI
                with patch.object(QFileDialog, "getOpenFileName", return_value=(str(var_path), "")):
                    window.open_history()
                self._wait(window)
                self.assertEqual(window.pages.currentIndex(), window.history_index)
                self.assertEqual(window.history_rev_a.count(), 1)
                window.compare_history()
                self._wait(window)
                self.assertIn("Nenhuma diferença", window.history_diff.toPlainText())

                # Commit pela GUI: a janela permanece utilizável e recarrega o histórico.
                storage.update(var_path, var_path.read_bytes(),
                               {**var, "modules": {"kde": {"colors": "BreezeLight"}}})
                window.commit_message.setText("feat(presets): ajusta perfil noite")
                window.git_commit_consent.setChecked(True)
                window.git_commit_btn.click()
                self._wait(window)
                self.assertEqual(window.history_rev_a.count(), 2)
                self.assertIn("Revisão registrada", window.statusBar().currentMessage())
            finally:
                window.close()
                app.processEvents()
