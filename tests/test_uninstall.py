"""Desinstalação pela interface: duas confirmações e dependências opcionais."""

import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication

from configurador_linux import uninstall
from configurador_linux.core import Environment, Inventory
from configurador_linux.gui import Window
from configurador_linux.kde_apply import Destination
from configurador_linux.security import Invalid


def done(code=0, out="", err=""):
    return subprocess.CompletedProcess([], code, out, err)


class UninstallTests(unittest.TestCase):
    def test_lists_only_what_pacman_would_remove(self):
        with patch("subprocess.run", return_value=done(out="pyside6\nconfigurador-linux\nreflector\n")):
            self.assertEqual(uninstall.dependencies(), ["pyside6", "reflector"])
        for result in (done(1), done(out="pyside6\n"), done(out="configurador-linux\n--root\n")):
            with patch("subprocess.run", return_value=result), self.assertRaises(Invalid):
                uninstall.dependencies()

    def test_removes_exactly_the_confirmed_names(self):
        with patch("subprocess.run", return_value=done()) as run:
            uninstall.remove(["reflector"])
        self.assertEqual(run.call_args.args[0][2:], ["/usr/bin/pacman", "-R", "--noconfirm", "--",
                                                     "configurador-linux", "reflector"])
        with patch("subprocess.run") as run, self.assertRaises(Invalid):
            uninstall.remove(["--root"])
        run.assert_not_called()
        for code, message in ((126, "Nada foi desinstalado"), (1, "falhou")):
            with patch("subprocess.run", return_value=done(code, err="falhou")):
                with self.assertRaisesRegex(Invalid, message):
                    uninstall.remove([])

    def test_window_asks_twice(self):
        app = QApplication.instance() or QApplication([])
        env = Environment("arch", "x86_64", "KDE", "wayland", "pessoa", "/home/pessoa", {}, "6.8.4")
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            window = Window(lambda *_: Inventory(env), Destination(root / "c", root / "d", root / "s"))
            while window.task:
                app.processEvents()

            def click(answers, mark=False):
                titles = []

                def ask(title, text, button=None, option=None):
                    titles.append((title, text))
                    if option is not None:
                        option.setChecked(mark)
                    return button is not None and answers[len(titles) - 1]

                with patch.object(window, "ask", ask), patch.object(uninstall, "remove") as remove, \
                        patch.object(uninstall, "dependencies", return_value=["reflector"]), \
                        patch.object(uninstall, "installed", return_value=True), \
                        patch.object(QApplication, "quit"):
                    window.uninstall_btn.click()
                    while window.task:
                        app.processEvents()
                    app.processEvents()
                return titles, remove

            for answers in ([False], [True, False]):
                titles, remove = click(answers)
                self.assertEqual(len(titles), len(answers))
                remove.assert_not_called()
            titles, remove = click([True, True])
            remove.assert_called_once_with([])
            self.assertNotIn("reflector", titles[1][1])
            titles, remove = click([True, True], mark=True)
            remove.assert_called_once_with(["reflector"])
            self.assertIn("reflector", titles[1][1])

            # Os diálogos reais, do clique à remoção: Cancelar é sempre o padrão.
            def press(labels):
                box = app.activeModalWidget()
                buttons = {button.text(): button for button in box.buttons()}
                if "Cancelar" in buttons:
                    self.assertIs(box.defaultButton(), buttons["Cancelar"])
                if box.checkBox() is not None:
                    box.checkBox().setChecked(True)
                if labels[1:]:
                    QTimer.singleShot(50, lambda: press(labels[1:]))
                buttons[labels[0]].click()

            for labels, calls in ((["Cancelar"], 0), (["Continuar", "Cancelar"], 0),
                                  (["Continuar", "Desinstalar", "Fechar"], 1)):
                with patch.object(uninstall, "remove") as remove, patch.object(QApplication, "quit"), \
                        patch.object(uninstall, "dependencies", return_value=["reflector"]), \
                        patch.object(uninstall, "installed", return_value=True):
                    QTimer.singleShot(50, lambda labels=labels: press(labels))
                    window.uninstall_btn.click()
                    while window.task:
                        app.processEvents()
                    app.processEvents()
                self.assertEqual(remove.call_count, calls)
            remove.assert_called_once_with(["reflector"])

            # Executado da pasta do projeto: só explica.
            with patch.object(window, "ask") as ask, patch.object(uninstall, "installed", return_value=False):
                window.uninstall_btn.click()
            self.assertEqual(ask.call_count, 1)
            window.close()


if __name__ == "__main__":
    unittest.main()
