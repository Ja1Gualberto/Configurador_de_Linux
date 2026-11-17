"""Prova PySide6 sem alterações de configuração; executar em VM como usuário comum."""

import os
import subprocess
import sys


def main():
    if os.geteuid() == 0:
        sys.exit("A GUI não pode ser executada como root.")
    result = subprocess.run(["systemd-detect-virt", "--vm"], capture_output=True, text=True)
    if result.returncode != 0:
        sys.exit("Esta prova deve ser executada em VM descartável.")
    try:
        from PySide6.QtCore import QThread, Signal
        from PySide6.QtWidgets import (
            QApplication, QCheckBox, QLabel, QMessageBox, QProgressBar,
            QPushButton, QVBoxLayout, QWidget,
        )
    except ImportError:
        sys.exit("PySide6 ausente. Instale python-pyside6 somente na VM autorizada.")

    class Worker(QThread):
        progress = Signal(int)
        outcome = Signal(str)
        failure = Signal(str)

        def __init__(self, fail, parent):
            super().__init__(parent)
            self.fail = fail

        def run(self):
            try:
                for value in range(101):
                    if self.isInterruptionRequested():
                        self.outcome.emit("Cancelado em um limite seguro.")
                        return
                    if self.fail and value == 40:
                        raise RuntimeError("Falha controlada da prova; nenhum arquivo foi alterado.")
                    self.progress.emit(value)
                    self.msleep(40)
                self.outcome.emit("Tarefa simulada concluída. Nenhuma configuração alterada.")
            except Exception as error:
                self.failure.emit(str(error))

    class Window(QWidget):
        def __init__(self):
            super().__init__()
            self.worker = None
            self.setWindowTitle("Etapa 0 — prova de responsividade (não é o produto)")
            self.resize(620, 260)
            layout = QVBoxLayout(self)
            self.label = QLabel("Mova a janela durante a tarefa. Nenhuma preferência será alterada.")
            layout.addWidget(self.label)
            self.fail = QCheckBox("Simular erro em 40%")
            layout.addWidget(self.fail)
            self.progress = QProgressBar()
            layout.addWidget(self.progress)
            self.start = QPushButton("Iniciar prova")
            self.start.clicked.connect(self.begin)
            layout.addWidget(self.start)
            self.cancel = QPushButton("Cancelar tarefa")
            self.cancel.setEnabled(False)
            self.cancel.clicked.connect(self.interrupt)
            layout.addWidget(self.cancel)

        def begin(self):
            decision = QMessageBox.question(
                self, "Decisão explícita", "Autoriza executar uma tarefa simulada de quatro segundos?"
            )
            if decision != QMessageBox.StandardButton.Yes:
                self.label.setText("Execução não autorizada.")
                return
            self.progress.setValue(0)
            self.label.setText("Executando; a janela deve continuar responsiva.")
            self.start.setEnabled(False)
            self.fail.setEnabled(False)
            self.cancel.setEnabled(True)
            self.worker = Worker(self.fail.isChecked(), self)
            self.worker.progress.connect(self.progress.setValue)
            self.worker.outcome.connect(self.label.setText)
            self.worker.failure.connect(self.show_error)
            self.worker.finished.connect(self.finished)
            self.worker.start()

        def show_error(self, message):
            self.label.setText(message)
            QMessageBox.warning(self, "Erro controlado", message)

        def finished(self):
            self.start.setEnabled(True)
            self.fail.setEnabled(True)
            self.cancel.setEnabled(False)
            self.worker.deleteLater()
            self.worker = None

        def interrupt(self):
            if self.worker is not None:
                self.worker.requestInterruption()

        def closeEvent(self, event):
            if self.worker is not None:
                self.worker.requestInterruption()
                self.label.setText("Aguarde o cancelamento seguro antes de fechar.")
                event.ignore()
            else:
                event.accept()

    application = QApplication.instance() or QApplication(sys.argv)
    window = Window()
    window.show()
    return application.exec()


if __name__ == "__main__":
    sys.exit(main())
