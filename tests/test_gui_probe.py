"""Prova gráfica offscreen; sem comandos externos ou alterações de preferências."""

import importlib.util
import os
from pathlib import Path
import subprocess
import time
import unittest
from unittest.mock import patch


SPEC = importlib.util.spec_from_file_location("gui_probe", Path(__file__).resolve().parents[1] / "experiments/gui/probe.py")
probe = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(probe)


@unittest.skipUnless(importlib.util.find_spec("PySide6"), "PySide6 não instalado; não instalar automaticamente")
class GuiTests(unittest.TestCase):
    def test_decisions_progress_error_cancel_and_close(self):
        with patch.dict(os.environ, {"QT_QPA_PLATFORM": "offscreen"}):
            from PySide6.QtCore import QElapsedTimer, QTimer
            from PySide6.QtWidgets import QApplication, QMessageBox

            app = QApplication.instance() or QApplication([])

            def simulate():
                window = next(widget for widget in app.topLevelWidgets() if widget.windowTitle().startswith("Etapa 0"))
                ticks = []
                timer = QTimer()
                timer.setInterval(10)
                timer.timeout.connect(lambda: ticks.append(True))
                timer.start()

                def wait_for_task():
                    deadline = QElapsedTimer()
                    deadline.start()
                    while window.worker is not None and deadline.elapsed() < 6000:
                        app.processEvents()
                        # Liberar o GIL também para o run() Python da QThread.
                        time.sleep(0.01)
                    self.assertIsNone(window.worker, "A tarefa não terminou no limite esperado")

                try:
                    window.start.click()
                    self.assertIsNone(window.worker)
                    self.assertIn("não autorizada", window.label.text())

                    window.start.click()
                    self.assertFalse(window.start.isEnabled())
                    wait_for_task()
                    self.assertEqual(window.progress.value(), 100)
                    self.assertIn("concluída", window.label.text())
                    self.assertGreater(len(ticks), 10, "Eventos da GUI devem continuar durante o trabalho")

                    window.fail.setChecked(True)
                    window.start.click()
                    wait_for_task()
                    self.assertIn("Falha controlada", window.label.text())

                    window.fail.setChecked(False)
                    window.start.click()
                    self.assertFalse(window.close(), "Fechar durante a tarefa deve pedir cancelamento seguro")
                    wait_for_task()
                    self.assertIn("Cancelado", window.label.text())
                    self.assertTrue(window.start.isEnabled())
                    return 0
                finally:
                    timer.stop()
                    if window.worker is not None:
                        window.worker.requestInterruption()
                        window.worker.wait(6000)
                        app.processEvents()
                    window.close()

            decisions = [QMessageBox.StandardButton.No] + [QMessageBox.StandardButton.Yes] * 3
            fake_vm = subprocess.CompletedProcess(["systemd-detect-virt", "--vm"], 0, "kvm\n", "")
            with patch.object(probe.os, "geteuid", return_value=1000):
                with patch.object(probe.subprocess, "run", return_value=fake_vm):
                    with patch.object(QMessageBox, "question", side_effect=decisions):
                        with patch.object(QMessageBox, "warning") as warning:
                            with patch.object(QApplication, "exec", side_effect=simulate):
                                self.assertEqual(probe.main(), 0)
                            warning.assert_called_once()


if __name__ == "__main__":
    unittest.main()
