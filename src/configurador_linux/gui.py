"""Interface de captura: diagnóstico → seleção → revisão → exportação."""

import base64
import sys
import os
import json
from pathlib import Path

from PySide6.QtCore import Qt, QThread, Signal
from PySide6.QtGui import QIcon, QPixmap
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QFileDialog, QHBoxLayout, QLabel, QLineEdit, QMainWindow,
    QPlainTextEdit, QPushButton, QStackedWidget, QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget,
)

from . import services, storage
from .core import LABELS, Selection
from .images import decode
from .security import Invalid


class Task(QThread):
    result = Signal(object)
    failed = Signal(str)

    def __init__(self, function, *args):
        super().__init__()
        self.function, self.args = function, args

    def run(self):
        try:
            value = self.function(*self.args)
        except FileExistsError:
            self.failed.emit("O destino já existe. Escolha outro nome.")
        except Invalid as error:
            self.failed.emit(str(error))
        except Exception:
            self.failed.emit("Operação não concluída. Verifique ambiente, caminho e permissões.")
        else:
            self.result.emit(value)


def readonly():
    widget = QPlainTextEdit()
    widget.setReadOnly(True)
    return widget


CHECKED = Qt.CheckState.Checked
UNCHECKED = Qt.CheckState.Unchecked
ROLE = Qt.ItemDataRole.UserRole
ORIGINS = {"external": "Externo; origem não confirmada", "unknown": "Desconhecida"}


class Window(QMainWindow):
    def __init__(self, discover=services.discover):
        super().__init__()
        self.discover = discover
        self.inventory = self.preset = self.task = None
        self.setWindowTitle("Configurador de Linux — Captura")
        self.resize(850, 560)
        self.pages = QStackedWidget()
        self.setCentralWidget(self.pages)

        diagnosis = self.page("1. Diagnóstico do ambiente")
        self.report = readonly()
        diagnosis.addWidget(self.report)
        self.refresh = self.button(diagnosis, "Atualizar diagnóstico", self.scan)
        self.select = self.button(diagnosis, "Selecionar itens →", lambda: self.pages.setCurrentIndex(1))

        selection = self.page("2. Selecione as preferências e os programas")
        self.filter = QLineEdit()
        self.filter.setPlaceholderText("Filtrar por nome (a seleção é preservada)")
        self.filter.textChanged.connect(self.filter_items)
        selection.addWidget(self.filter)
        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(["Incluir / item", "Valor ou versão", "Origem", "Confirmo que veio do AUR"])
        selection.addWidget(self.tree)
        nav = QHBoxLayout()
        selection.addLayout(nav)
        self.button(nav, "← Diagnóstico", lambda: self.pages.setCurrentIndex(0))
        self.button(nav, "Revisar seleção →", self.review)

        review = self.page("3. Revise o conteúdo que será exportado")
        self.preview = readonly()
        review.addWidget(self.preview)
        self.thumbnail = QLabel()
        review.addWidget(self.thumbnail)
        self.consent = QCheckBox("Revisei os valores, os programas e os recursos selecionados.")
        review.addWidget(self.consent)
        nav = QHBoxLayout()
        review.addLayout(nav)
        self.button(nav, "← Seleção", lambda: self.pages.setCurrentIndex(1))
        self.save = self.button(nav, "Exportar JSON…", self.save_as)
        self.consent.toggled.connect(self.save.setEnabled)
        self.scan()

    def page(self, title):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.addWidget(QLabel(title))
        self.pages.addWidget(page)
        return layout

    @staticmethod
    def button(layout, title, slot):
        button = QPushButton(title)
        button.clicked.connect(slot)
        layout.addWidget(button)
        return button

    def start_task(self, label, callback, function, *args):
        self.pages.setEnabled(False)
        self.statusBar().showMessage(label)
        self.task = Task(function, *args)
        self.task.result.connect(callback)
        self.task.failed.connect(self.statusBar().showMessage)
        self.task.finished.connect(self.task_finished)
        self.task.start()

    def task_finished(self):
        self.pages.setEnabled(True)
        self.task.deleteLater()
        self.task = None

    def closeEvent(self, event):
        if self.task is not None:
            event.ignore()
            self.statusBar().showMessage("Aguarde o término da operação.")
        else:
            super().closeEvent(event)

    def scan(self):
        app = QApplication.instance()
        self.select.setEnabled(False)
        self.report.clear()
        self.tree.clear()
        self.inventory = self.preset = None
        self.start_task("Consultando ambiente e bases locais…", self.display, self.discover,
                        QIcon.themeName(), app.font().toString(), len(app.screens()), app.platformName())

    def display(self, result):
        self.inventory = result
        env = result.environment
        tools = ", ".join(f"{tool}: {'sim' if available else 'ausente'}"
                          for tool, available in env.tools.items())
        self.report.setPlainText("\n".join([
            f"Distribuição: {env.distribution} / {env.architecture}",
            f"Desktop: {env.desktop} / {env.session} · Plasma: {env.plasma or 'não detectado'}",
            f"Somente neste diagnóstico: usuário {env.user}, pasta pessoal {env.home}",
            f"Ferramentas: {tools}", f"{len(result.preferences)} preferências; {len(result.packages)} pacotes.",
            "Estado atual, sem comparação com instalação de referência.",
            "Repositório indica nome e versão encontrados nas bases locais, não prova de procedência.",
            "Apenas campos conhecidos são lidos. Revise nomes e imagens antes de compartilhar.",
            *result.warnings,
        ]))
        for key, value in result.preferences.items():
            self.add_item("kde", key, LABELS[key], value, "KDE")
        for name, package in sorted(result.packages.items()):
            item = self.add_item("package", name, name, package.version,
                                 package.repository or ORIGINS[package.origin])
            if package.origin == "external":
                item.setCheckState(3, UNCHECKED)
        self.tree.resizeColumnToContents(0)
        self.filter_items(self.filter.text())
        self.select.setEnabled(bool(self.tree.topLevelItemCount()) and env.supported)
        self.statusBar().showMessage("Diagnóstico concluído.")

    def add_item(self, group, key, title, value, origin):
        item = QTreeWidgetItem([title, value, origin])
        item.setData(0, ROLE, (group, key))
        item.setCheckState(0, UNCHECKED)
        self.tree.addTopLevelItem(item)
        return item

    def items(self):
        for i in range(self.tree.topLevelItemCount()):
            yield self.tree.topLevelItem(i)

    def filter_items(self, query):
        for item in self.items():
            item.setHidden(query.casefold() not in item.text(0).casefold())

    def review(self):
        prefs, programs, aur = set(), set(), set()
        for item in self.items():
            if item.checkState(0) != CHECKED:
                continue
            group, key = item.data(0, ROLE)
            (prefs if group == "kde" else programs).add(key)
            if group == "package" and item.checkState(3) == CHECKED:
                aur.add(key)
        if not (prefs or programs):
            self.statusBar().showMessage("Selecione ao menos um item.")
            return
        try:
            self.preset = services.review(self.inventory, Selection(frozenset(prefs), frozenset(programs),
                                                                  frozenset(aur)))
        except Invalid as error:
            self.statusBar().showMessage(str(error))
            return
        summary = {**self.preset, "resources": {
            digest: {"media_type": asset["media_type"], "conteúdo": "Imagem do sistema incluída no JSON"}
            for digest, asset in self.preset["resources"].items()}}
        self.preview.setPlainText(json.dumps(summary, ensure_ascii=False, indent=2))
        self.thumbnail.clear()
        for asset in self.preset["resources"].values():
            image = decode(base64.b64decode(asset["base64"]), thumbnail=True)
            self.thumbnail.setPixmap(QPixmap.fromImage(image))
        self.consent.setChecked(False)
        self.save.setEnabled(False)
        self.pages.setCurrentIndex(2)
        self.statusBar().showMessage("Usuário e pasta pessoal não integram a exportação.")

    def save_as(self):
        if self.preset is None or not self.consent.isChecked():
            return
        name, _ = QFileDialog.getSaveFileName(self, "Exportar como arquivo novo", str(Path.home() / "preset.json"),
                                               "Preset (*.json)", options=QFileDialog.Option.DontConfirmOverwrite)
        if name:
            self.start_task("Exportando…", self.saved, storage.export, Path(name), self.preset)

    def saved(self, _):
        self.statusBar().showMessage("Preset exportado.")


def main():
    if os.geteuid() == 0:
        print("Execute como usuário comum.", file=sys.stderr)
        return 1
    app = QApplication(sys.argv)
    window = Window()
    window.show()
    return app.exec()
