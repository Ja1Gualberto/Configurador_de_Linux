"""Interface de captura, aplicação e recuperação."""

import base64
import sys
import os
import json
from pathlib import Path

from PySide6.QtCore import Qt, QThread, Signal
from PySide6.QtGui import QIcon, QPixmap
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QComboBox, QFileDialog, QHBoxLayout, QLabel, QLineEdit, QMainWindow,
    QPlainTextEdit, QPushButton, QStackedWidget, QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget,
)

from . import application, programs, services, storage
from .core import LABELS, Selection
from .gui_packages import PackageWorkflow
from .images import decode
from .kde_apply import Destination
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
    def __init__(self, discover=services.discover, destination=None):
        super().__init__()
        self.discover = discover
        self.inventory = self.preset = self.task = None
        self.destination = destination if destination is not None else Destination()
        self.apply_preset = self.proposal = None
        self.package_requirements = ()
        self.setWindowTitle("Configurador de Linux")
        self.resize(850, 560)
        self.pages = QStackedWidget()
        self.setCentralWidget(self.pages)

        diagnosis = self.page("1. Diagnóstico do ambiente")
        self.report = readonly()
        diagnosis.addWidget(self.report)
        self.refresh = self.button(diagnosis, "Atualizar diagnóstico", self.scan)
        self.select = self.button(diagnosis, "Selecionar itens →", lambda: self.pages.setCurrentIndex(1))
        actions = QHBoxLayout()
        diagnosis.addLayout(actions)
        self.button(actions, "Importar para aplicar…", self.open_preset)
        self.button(actions, "Recuperar backup…", self.open_backups)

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
        self.setup_apply()
        self.packages = PackageWorkflow(self)
        self.scan()

    def setup_apply(self):
        self.apply_index = self.pages.count()
        layout = self.page("Aplicação — escolha preferências e programas para comparar")
        self.apply_items = QTreeWidget()
        self.apply_items.setHeaderLabels(["Incluir", "Valor do preset"])
        layout.addWidget(self.apply_items)
        self.asset_preview = QLabel()
        layout.addWidget(self.asset_preview)
        nav = QHBoxLayout()
        layout.addLayout(nav)
        self.button(nav, "← Início", lambda: self.pages.setCurrentIndex(0))
        self.button(nav, "Gerar prévia →", self.plan_apply)

        self.backups_index = self.pages.count()
        layout = self.page("Recuperação — escolha um backup privado deste usuário")
        self.backup_path = QLabel()
        self.backup_path.setWordWrap(True)
        self.backup_path.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        layout.addWidget(self.backup_path)
        self.backup_ids = QComboBox()
        layout.addWidget(self.backup_ids)
        layout.addStretch()
        nav = QHBoxLayout()
        layout.addLayout(nav)
        self.button(nav, "← Início", lambda: self.pages.setCurrentIndex(0))
        self.preview_backup = self.button(nav, "Prévia de restauração →", self.plan_restore)

        self.decision_index = self.pages.count()
        layout = self.page("Prévia — nada foi alterado. Marque somente o que autoriza.")
        self.decisions = QTreeWidget()
        self.decisions.setHeaderLabels(["Decisão / item", "Atual", "Pretendido", "Estado e motivo"])
        layout.addWidget(self.decisions)
        self.apply_notes = QLabel()
        self.apply_notes.setWordWrap(True)
        layout.addWidget(self.apply_notes)
        self.force_restore = QCheckBox("Autorizo substituir alterações posteriores nos itens de backup marcados.")
        layout.addWidget(self.force_restore)
        nav = QHBoxLayout()
        layout.addLayout(nav)
        self.button(nav, "← Voltar", self.back_from_decisions)
        self.commit_plan = self.button(nav, "Executar somente o autorizado", self.commit_proposal)

        self.result_index = self.pages.count()
        layout = self.page("Relatório — resultado por item")
        self.apply_report = readonly()
        layout.addWidget(self.apply_report)
        nav = QHBoxLayout()
        layout.addLayout(nav)
        self.button(nav, "← Início", lambda: self.pages.setCurrentIndex(0))
        self.button(nav, "Recuperar backup…", self.open_backups)

    def open_preset(self):
        name, _ = QFileDialog.getOpenFileName(self, "Importar preset para revisão", str(Path.home()), "Preset (*.json)")
        if name:
            self.start_task("Validando preset e recursos…", self.show_import, storage.load, Path(name))

    def show_import(self, preset):
        self.apply_preset = preset
        self.apply_items.clear()
        self.asset_preview.clear()
        for key, value in preset["modules"]["kde"].items():
            message = value
            if key == "wallpaper":
                message = "Padrão do Plasma" if value == "default" else "Imagem incluída no preset"
            item = QTreeWidgetItem([LABELS[key], message])
            item.setData(0, ROLE, key)
            item.setCheckState(0, UNCHECKED)
            self.apply_items.addTopLevelItem(item)
        for program in preset["programs"]:
            item = QTreeWidgetItem([program["name"], f"{program['version']} / {program['origin']}"])
            item.setData(0, ROLE, ("package", program["name"]))
            item.setCheckState(0, UNCHECKED)
            self.apply_items.addTopLevelItem(item)
        for resource in preset["resources"].values():
            image = decode(base64.b64decode(resource["base64"]), thumbnail=True)
            self.asset_preview.setPixmap(QPixmap.fromImage(image))
        self.apply_items.resizeColumnToContents(0)
        self.pages.setCurrentIndex(self.apply_index)
        self.statusBar().showMessage(
            f"Preset validado. {len(preset['programs'])} programa(s) disponíveis para seleção.")

    @staticmethod
    def checked(tree):
        return frozenset(tree.topLevelItem(i).data(0, ROLE) for i in range(tree.topLevelItemCount())
                         if tree.topLevelItem(i).checkState(0) == CHECKED)

    def plan_apply(self):
        selected = self.checked(self.apply_items)
        preferences = frozenset(key for key in selected if isinstance(key, str))
        packages = frozenset(key[1] for key in selected if isinstance(key, (tuple, list)) and key[0] == "package")
        if packages:
            self.packages.start(self.apply_preset, packages, preferences)
        elif preferences:
            self.plan_preferences(preferences)
        else:
            self.statusBar().showMessage("Selecione ao menos uma preferência ou um programa.")

    def plan_preferences(self, keys, installed_programs=()):
        self.package_requirements = tuple(installed_programs)
        preset = {**self.apply_preset, "programs": []} if self.package_requirements else self.apply_preset
        self.start_task("Comparando sem alterar o destino…", self.show_proposal, programs.with_installed,
                        self.package_requirements, application.plan, self.destination, preset, keys)

    def open_backups(self):
        self.start_task("Localizando backups privados…", self.show_backups, self.destination.backups.list)

    def show_backups(self, identifiers):
        self.backup_path.setText(str(self.destination.backups.root))
        self.backup_ids.clear()
        self.backup_ids.addItems(identifiers)
        self.preview_backup.setEnabled(bool(identifiers))
        self.pages.setCurrentIndex(self.backups_index)
        self.statusBar().showMessage("Selecione um backup." if identifiers else "Não há backups neste destino.")

    def plan_restore(self):
        self.start_task("Comparando com o backup, sem restaurar…", self.show_proposal, application.recovery,
                        self.destination, self.backup_ids.currentText())

    def show_proposal(self, proposal):
        self.proposal = proposal
        self.decisions.clear()
        recovering = isinstance(proposal, application.Recovery)
        if recovering:
            self.package_requirements = ()
        self.force_restore.setChecked(False)
        self.force_restore.setVisible(recovering and bool(proposal.conflicts))
        for change in proposal.items:
            name = LABELS.get(change.key, "Arquivo kdeglobals (restauração integral)")
            status = change.status + (" — " + change.detail if change.detail else "")
            item = QTreeWidgetItem([name, change.current, change.desired, status])
            item.setData(0, ROLE, change.key)
            if change.status == "decisão":
                item.setCheckState(0, UNCHECKED)
            self.decisions.addTopLevelItem(item)
        self.decisions.resizeColumnToContents(0)
        notes = (
            "O estado substituído também recebe backup. Restaurar kdeglobals substitui o arquivo inteiro."
            if recovering else "\n".join(proposal.warnings)
        )
        self.apply_notes.setText(notes)
        self.pages.setCurrentIndex(self.decision_index)
        self.statusBar().showMessage("Desmarcado = preservar o estado atual.")

    def back_from_decisions(self):
        self.pages.setCurrentIndex(self.backups_index if isinstance(self.proposal, application.Recovery)
                                   else self.apply_index)

    def commit_proposal(self):
        selected = self.checked(self.decisions)
        if isinstance(self.proposal, application.Recovery):
            force = self.force_restore.isChecked()
            if selected & self.proposal.conflicts and not force:
                self.statusBar().showMessage("Confirme separadamente a substituição de alterações posteriores.")
                return
            method, args = application.restore, (force,)
        else:
            method, args = application.execute, ()
        self.start_task("Revalidando e executando somente as mudanças autorizadas…", self.show_result,
                        programs.with_installed, self.package_requirements, method,
                        self.destination, self.proposal, selected, *args)

    def show_result(self, result):
        lines = [f"Programa {item.name}: {item.status} — {item.detail}" for item in self.package_requirements]
        for item in result.items:
            name = LABELS.get(item.key, "Arquivo kdeglobals")
            lines.append(f"{name}: {item.status}" + (f" — {item.detail}" if item.detail else ""))
        if result.backup:
            lines.extend(("", f"Backup privado: {result.backup}", "Não compartilhe arquivos de backup."))
            # Um inventário anterior à escrita não deve alimentar nova captura.
            self.select.setEnabled(False)
            self.report.setPlainText("Atualize o diagnóstico antes de capturar o estado atual.")
        if result.warning:
            lines.extend(("", result.warning))
        lines.extend(("", "Reabra os aplicativos para verificar cores, ícones ou fonte. Nenhuma sessão foi encerrada."))
        self.apply_report.setPlainText("\n".join(lines))
        self.pages.setCurrentIndex(self.result_index)
        self.statusBar().showMessage("Operação finalizada; confira o relatório.")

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
