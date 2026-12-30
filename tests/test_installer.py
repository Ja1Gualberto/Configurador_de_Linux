"""Fluxo da janela do instalador, com pacman, pkexec, qml6 e konsole simulados."""

from hashlib import sha256
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1] / "packaging"

# A janela simulada registra as páginas e clica no botão principal, exceto em "Abrir".
WINDOW = r'''
echo "EVENT ready"
for state; do :; done
last=
for _ in $(seq 100); do
    text=$(cat "$state" 2>/dev/null)  # uma leitura só: o arquivo pode mudar entre duas
    page=$(printf '%s\n' "$text" | head -n 1)
    if [ -n "$page" ] && [ "$text" != "$last" ]; then
        last=$text
        printf '%s\n' "$text" >>"$OUT/pages"
        case $page in
            review) n=$((${n:-0} + 1)); [ $n -gt "${CLICKS:-1}" ] && exit; echo "EVENT review" ;;
            retry) echo "EVENT retry" ;;
            done|error) exit ;;
        esac
    fi
    sleep 0.05
done
'''
PACMAN = r'''
case $1 in
    -Q) echo "python ${PYTHON_HERE:-3.14.1-1}" ;;
    -T) echo pyside6; exit 127 ;;
    -Up) [ -z "$PLAN_FAILS" ] || { echo "conflito" >&2; exit 1; }; echo "• pyside6 6"; echo "• configurador-linux 1" ;;
esac
'''


class InstallerWindowTests(unittest.TestCase):
    def run_installer(self, *, damaged=False, pkexec='echo "$@" >>"$OUT/root"; echo ok; sleep 1', window=WINDOW, **env):
        with tempfile.TemporaryDirectory() as folder:
            folder = Path(folder)
            (folder / "bin").mkdir()
            for name, body in {"pacman": PACMAN, "qml6": window, "pkexec": pkexec,
                               "konsole": 'echo aberto >"$OUT/terminal"', "setsid": "exit 9"}.items():
                tool = folder / "bin" / name
                tool.write_text("#!/bin/sh\n" + body + "\n")
                tool.chmod(0o755)
            package = b"pacote\n\x00binario"
            script = (ROOT / "instalador.sh").read_text()
            script = script.replace("@SHA256@", sha256(package).hexdigest()).replace("@PYTHON@", "3.14")
            script = script.replace("@DEPENDS@", "python").replace("@QML@", (ROOT / "instalador.qml").read_text())
            installer = folder / "Instalar Configurador"
            installer.write_bytes(script.encode() + (b"x" if damaged else b"") + package)
            (folder / "tmp").mkdir()
            result = subprocess.run(
                ["bash", installer], stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=30,
                env={**os.environ, "PATH": f"{folder}/bin:{os.environ['PATH']}", "OUT": str(folder),
                     "TMPDIR": str(folder / "tmp"), **env})
            self.assertEqual(list((folder / "tmp").iterdir()), [], "sobrou arquivo temporário")

            def read(name):
                path = folder / name
                return path.read_text() if path.exists() else ""
            return result, read("pages"), read("root"), read("terminal")

    def test_installs_after_showing_everything(self):
        result, pages, root, terminal = self.run_installer()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("• pyside6 6\n• configurador-linux 1", pages)
        self.assertIn("Faltam programas", pages)
        self.assertIn("Instalando…", pages)
        self.assertIn("Tudo pronto", pages)
        self.assertIn("pacman -U --noconfirm", root)
        self.assertEqual(terminal, "")

    def test_closing_or_refusing_the_password_installs_nothing(self):
        _, pages, root, _ = self.run_installer(CLICKS="0")
        self.assertEqual(root, "")
        self.assertNotIn("Aguardando", pages)
        _, pages, _, terminal = self.run_installer(pkexec="exit 126")
        self.assertIn("nada foi instalado", pages)
        self.assertNotIn("Tudo pronto", pages)
        self.assertEqual(terminal, "")

    def test_failures_are_explained_and_offer_the_terminal(self):
        for options in ({"PLAN_FAILS": "1"}, {"pkexec": "echo conflito; exit 1"}):
            _, pages, _, terminal = self.run_installer(**options)
            self.assertIn("A instalação não terminou", pages)
            self.assertIn("conflito", pages)
            self.assertEqual(terminal, "aberto\n")

    def test_refuses_damaged_file_and_other_python(self):
        _, pages, root, _ = self.run_installer(damaged=True)
        self.assertIn("Arquivo incompleto", pages)
        self.assertEqual(root, "")
        _, pages, root, _ = self.run_installer(PYTHON_HERE="3.15.0-1")
        self.assertIn("Versão do Python diferente", pages)
        self.assertEqual(root, "")

    def test_window_that_does_not_open_falls_back_to_the_terminal(self):
        _, _, root, terminal = self.run_installer(window="exit 1")
        self.assertEqual((root, terminal), ("", "aberto\n"))


if __name__ == "__main__":
    unittest.main()
