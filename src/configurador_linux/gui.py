"""Interface de captura, aplicação e recuperação."""

import base64
import inspect
import sys
import os
import json
import re
import unicodedata
from pathlib import Path

from PySide6.QtCore import Qt, QThread, QTimer, Signal
from PySide6.QtGui import QIcon, QPixmap
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QComboBox, QFileDialog, QHBoxLayout, QLabel, QLineEdit, QMainWindow,
    QMessageBox, QPlainTextEdit, QPushButton, QStackedWidget, QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget,
)

from . import application, comparison, gallery, git_history, profiles, programs, references, services, storage, uninstall
from .core import Selection
from .gui_packages import PackageWorkflow
from .home import Banner, Busy, LoadingScreen, StepBar, app_icon, build_home, fade_over, fill_cards, page_header
from .images import decode
from .kde_apply import Destination
from .module_specs import ALL_LABELS, MODULE_SPECS, display_value
from .security import Invalid
from .selection import DEPENDENCY, SECTIONS, SelectionTree


class Task(QThread):
    result = Signal(object)
    failed = Signal(str)
    progress = Signal(int)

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


def profile_slug(name):
    """Identificador interno do perfil: o formato não aceita espaços nem acentos."""
    plain = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()
    slug = re.sub(r"[^A-Za-z0-9._-]+", "-", plain).strip("-._")[:64]
    if name and (not slug or "/" in name or "\\" in name or name.startswith(".") or len(name) > 100
                 or not name.isprintable()):
        raise Invalid("Nome de preset inválido: use letras ou números, sem barras.")
    return slug or None


def free_path(path):
    """O próprio caminho ou, se já houver arquivo, o nome seguido de 1, 2, 3…"""
    candidate, number = path, 0
    while os.path.lexists(candidate):
        number += 1
        candidate = path.with_name(f"{path.stem}{number}{path.suffix}")
    return candidate


def readonly():
    widget = QPlainTextEdit()
    widget.setReadOnly(True)
    return widget


CHECKED = Qt.CheckState.Checked
UNCHECKED = Qt.CheckState.Unchecked
ROLE = Qt.ItemDataRole.UserRole
READY_HOLD_MS = 1200  # tempo com a mensagem de diagnóstico pronto
ORIGINS = {"external": "Externo; origem não confirmada", "unknown": "Desconhecida"}


class Window(QMainWindow):
    def __init__(self, discover=services.discover, destination=None):
        super().__init__()
        self.discover = discover
        self.inventory = self.preset = self.task = None
        self.destination = destination if destination is not None else Destination()
        self.apply_preset = self.resolved_preset = self.proposal = None
        self.update_target = None
        self.history_path = None
        self.package_requirements = ()
        self.setWindowTitle("Configurador de Linux")
        self.resize(1000, 660)
        self.pages = QStackedWidget()
        self.setCentralWidget(self.pages)
        self.busy = Busy(self, self.pages)

        self.report = readonly()
        self.pages.addWidget(build_home(self, self.report))

        selection_page = QWidget()
        selection = QVBoxLayout(selection_page)
        self.pages.addWidget(selection_page)
        selection.addWidget(page_header(
            "Escolha o que salvar",
            "Os programas que você instalou já vêm marcados; preferências, não. Nada muda no computador. "
            "Na próxima tela você confere tudo antes de exportar.",
            ("← Voltar", lambda: self.pages.setCurrentIndex(0)),
            ("Revisar seleção →", self.review), step=2))
        self.selection_mode = QLabel("Modo: nova captura")
        selection.addWidget(self.selection_mode)
        self.filter = QLineEdit()
        self.filter.setPlaceholderText("Filtrar por nome (a seleção é preservada)")
        self.filter.textChanged.connect(self.filter_items)
        selection.addWidget(self.filter)
        self.tree = SelectionTree()
        self.tree.setHeaderLabels(["Incluir / item", "Valor ou versão", "Origem", "Confirmo que veio do AUR"])
        selection.addWidget(self.tree.dependencies)
        selection.addWidget(self.tree.master)
        selection.addWidget(self.tree)

        review = self.page("Revise o conteúdo que será exportado")
        review.insertWidget(0, StepBar(3), 0, Qt.AlignmentFlag.AlignHCenter)
        review.itemAt(0).widget().setMinimumWidth(560)
        self.preview = readonly()
        review.addWidget(self.preview)
        self.thumbnail = QLabel()
        review.addWidget(self.thumbnail)
        self.profile_name = QLineEdit()
        self.profile_name.setPlaceholderText("Ex.: WorkLab")
        name_label = QLabel("Nome do preset (vira o nome do arquivo)")
        name_label.setBuddy(self.profile_name)
        review.addWidget(name_label)
        review.addWidget(self.profile_name)
        self.review_banner = Banner()
        review.addWidget(self.review_banner)
        self.consent = QCheckBox("Revisei os valores, as diferenças, os programas e os recursos selecionados.")
        review.addWidget(self.consent)
        nav = QHBoxLayout()
        review.addLayout(nav)
        self.button(nav, "← Seleção", lambda: self.pages.setCurrentIndex(1))
        self.update_btn = self.button(nav, "Atualizar arquivo original", self.update_existing)
        self.update_btn.setVisible(False)
        self.update_btn.setEnabled(False)
        self.save = self.button(nav, "Exportar JSON…", self.save_as)
        self.consent.toggled.connect(self._sync_review_buttons)
        self.setup_apply()
        self.setup_history()
        self.packages = PackageWorkflow(self)
        self.gallery = gallery.Gallery(page_header(
            "Galeria de presets",
            "Veja como cada preset se parece e o que ele traz. Escolher um só abre a prévia.",
            ("← Voltar", lambda: self.pages.setCurrentIndex(0)),
            ("Adicionar preset…", self.choose_preset_to_add)), self.show_import,
            self.update_from_gallery, self.open_recapture)
        self.pages.addWidget(self.gallery)
        self.loading = LoadingScreen(services.STEPS)
        self.pages.addWidget(self.loading)
        self.scan()

    def setup_apply(self):
        self.apply_index = self.pages.count()
        self.apply_masters = []
        layout = self.page("Aplicação — confira o preset efetivo e escolha o que comparar")
        self.effective_summary = readonly()
        self.effective_summary.setMaximumHeight(160)
        layout.addWidget(self.effective_summary)
        marks = QHBoxLayout()
        layout.addLayout(marks)
        for title, programs_group in (("Marcar todas as preferências", False), ("Marcar todos os programas", True)):
            box = QCheckBox(title)
            box.clicked.connect(lambda checked, group=programs_group: self.mark_apply(group, checked))
            marks.addWidget(box)
            self.apply_masters.append(box)
        marks.addStretch(1)
        self.apply_items = QTreeWidget()
        self.apply_items.setHeaderLabels(["Incluir", "Valor do preset", "Origem na composição"])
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

    def setup_history(self):
        self.history_index = self.pages.count()
        layout = self.page("Histórico Git — consultar revisões e comparar versões (sem envio automático)")
        self.history_file = QLabel()
        self.history_file.setWordWrap(True)
        layout.addWidget(self.history_file)
        row = QHBoxLayout()
        layout.addLayout(row)
        self.history_rev_a = QComboBox()
        row.addWidget(self.history_rev_a)
        self.history_rev_b = QComboBox()
        row.addWidget(self.history_rev_b)
        self.compare_btn = self.button(row, "Comparar versões", self.compare_history)
        self.history_diff = readonly()
        layout.addWidget(self.history_diff)
        commit_row = QHBoxLayout()
        layout.addLayout(commit_row)
        self.commit_message = QLineEdit()
        self.commit_message.setPlaceholderText("Mensagem explícita para commit local deste .json (opcional)")
        commit_row.addWidget(self.commit_message)
        self.git_commit_consent = QCheckBox("Autorizo registrar apenas este arquivo no Git local (sem push).")
        layout.addWidget(self.git_commit_consent)
        self.git_commit_btn = self.button(layout, "Registrar commit local", self.commit_history)
        self.git_commit_btn.setEnabled(False)
        self.commit_message.textChanged.connect(self._sync_commit_button)
        self.git_commit_consent.toggled.connect(self._sync_commit_button)
        self.button(layout, "← Início", lambda: self.pages.setCurrentIndex(0))

    def _sync_commit_button(self, *_):
        self.git_commit_btn.setEnabled(
            bool(self.history_path) and self.git_commit_consent.isChecked()
            and bool(self.commit_message.text().strip())
        )

    def _sync_review_buttons(self, *_):
        checked = self.consent.isChecked()
        self.save.setEnabled(checked)
        self.update_btn.setEnabled(checked and self.update_target is not None)

    def start_new_capture(self):
        self.home_banner.hide()
        self.update_target = None
        self.selection_mode.setText("Modo: nova captura")
        self.pages.setCurrentIndex(1)

    def open_gallery(self, folder=None, source=None):
        """Mostrar os presets do projeto (`folder`) e os do usuário, incluindo antes `source`, se houver."""
        bundled, own = Path(folder or gallery.default_folder()), self.destination.presets

        def read():
            added = gallery.add(source, own, bundled) if source else None
            return own, gallery.load(bundled) + gallery.load(own), added

        def failed(reason):
            if source:
                self.gallery.banner.announce(f"O preset não foi adicionado. {reason}", ok=False)
            self.statusBar().showMessage(reason)

        self.gallery_bundled = bundled
        self.gallery.banner.hide()
        self.start_task("Validando e adicionando o preset…" if source else "Lendo os presets disponíveis…",
                        self.show_gallery, read, on_error=failed)

    def choose_preset_to_add(self):
        name, _ = QFileDialog.getOpenFileName(self, "Adicionar preset à galeria", str(Path.home()), "Preset (*.json)")
        if name:
            self.open_gallery(self.gallery_bundled, name)

    def show_gallery(self, loaded):
        own, entries, added = loaded
        self.gallery.show_entries(own, entries)
        self.pages.setCurrentWidget(self.gallery)
        self.statusBar().showMessage(f"{len(entries)} preset(s) na galeria.")
        if added:
            self.gallery.banner.announce(f"Preset adicionado à galeria: {added.stem}")

    def open_preset(self):
        name, _ = QFileDialog.getOpenFileName(self, "Importar preset para revisão", str(Path.home()), "Preset (*.json)")
        if name:
            self.start_task("Validando e compondo preset…", self.show_import, storage.load_resolved, Path(name))

    def show_import(self, loaded):
        resolved = loaded if isinstance(loaded, profiles.ResolvedPreset) else profiles.resolve(loaded)
        self.resolved_preset = resolved
        preset = resolved.effective
        self.apply_preset = preset
        self.effective_summary.setPlainText(profiles.format_summary(resolved))
        self.apply_items.clear()
        for box in self.apply_masters:
            box.setChecked(False)
        self.asset_preview.clear()
        for key, value in profiles.flatten_modules(preset).items():
            message = display_value(key, value)
            if key == "wallpaper":
                message = "Padrão do Plasma" if value == "default" else "Imagem incluída no preset"
            origin_key = f"kde:{key}" if ":" not in key else key
            origin = resolved.origins.get(origin_key, "")
            item = QTreeWidgetItem([ALL_LABELS.get(key, key), message, origin])
            item.setData(0, ROLE, key)
            item.setCheckState(0, UNCHECKED)
            self.apply_items.addTopLevelItem(item)
        for program in preset["programs"]:
            origin = resolved.origins.get(f"program:{program['name']}", "")
            item = QTreeWidgetItem([program["name"], f"{program['version']} / {program['origin']}", origin])
            item.setData(0, ROLE, ("package", program["name"]))
            item.setCheckState(0, UNCHECKED)
            self.apply_items.addTopLevelItem(item)
        for resource in preset["resources"].values():
            image = decode(base64.b64decode(resource["base64"]), thumbnail=True)
            self.asset_preview.setPixmap(QPixmap.fromImage(image))
        self.apply_items.resizeColumnToContents(0)
        self.pages.setCurrentIndex(self.apply_index)
        self.statusBar().showMessage(
            f"Preset efetivo composto ({len(resolved.chain)} camada(s)); "
            f"{len(preset['programs'])} programa(s) disponíveis.")

    def _can_recapture(self):
        if self.inventory is not None and self.inventory.environment.supported:
            return True
        self.statusBar().showMessage("Atualize o diagnóstico em um ambiente suportado antes de recapturar.")
        return False

    def recapture(self, path):
        self.start_task("Carregando preset para recaptura…", self.prepare_recapture,
                        lambda p: (p, *storage.load_raw(p)), Path(path))

    def open_recapture(self):
        if not self._can_recapture():
            return
        name, _ = QFileDialog.getOpenFileName(self, "Selecionar preset para atualizar", str(Path.home()),
                                              "Preset (*.json)")
        if name:
            self.recapture(name)

    def update_from_gallery(self, path):
        if not self._can_recapture():
            return
        if not os.access(path.parent, os.W_OK):
            # Os presets do pacote instalado são somente leitura: atualiza-se uma cópia do usuário.
            try:
                path = gallery.add(path, self.destination.presets, self.gallery_bundled)
            except (Invalid, OSError) as error:
                self.statusBar().showMessage(f"Não foi possível copiar o preset: {error}")
                return
        self.recapture(path)

    def prepare_recapture(self, loaded):
        path, doc, raw = loaded
        selection, missing = services.selection_from_preset(self.inventory, doc)
        self.update_target = (path, raw, doc)
        self.selection_mode.setText(f"Modo: atualização de {path.name}")
        if doc["schema_version"] == 2:
            self.profile_name.setText(doc["profile"])
        else:
            self.profile_name.clear()
        for item in self.items():
            group, key = item.data(0, ROLE)
            checked = (key in selection.preferences) if group != "package" else (key in selection.packages)
            item.setCheckState(0, CHECKED if checked else UNCHECKED)
            if group == "package" and item.checkState(3) in (CHECKED, UNCHECKED):
                item.setCheckState(3, CHECKED if key in selection.confirmed_aur else UNCHECKED)
        self.pages.setCurrentIndex(1)
        self.statusBar().showMessage(
            " ".join(missing) if missing else "Itens do preset anterior marcados para recaptura.")

    def open_history(self):
        name, _ = QFileDialog.getOpenFileName(self, "Consultar histórico Git de preset", str(Path.home()), "Preset (*.json)")
        if name:
            path = Path(name)
            self.start_task("Consultando histórico local no Git…", self.show_history,
                            lambda p: (p, git_history.history(p)), path)

    def show_history(self, loaded):
        path, entries = loaded
        self.history_path = path
        self.history_file.setText(f"Arquivo: {path}")
        self.history_rev_a.clear()
        self.history_rev_b.clear()
        self.history_rev_b.addItem("Estado atual no disco", None)
        for item in entries:
            label = f"{item.short} — {item.date} — {item.subject}"
            self.history_rev_a.addItem(label, item.commit)
            self.history_rev_b.addItem(label, item.commit)
        self.compare_btn.setEnabled(bool(entries))
        self.commit_message.clear()
        self.git_commit_consent.setChecked(False)
        self._sync_commit_button()
        self.history_diff.setPlainText(
            f"{len(entries)} revisão(ões) encontrada(s). Selecione duas versões para comparar."
            if entries else "Nenhuma revisão anterior para este arquivo no repositório Git."
        )
        self.pages.setCurrentIndex(self.history_index)
        self.statusBar().showMessage("Histórico Git carregado.")

    def compare_history(self):
        if not self.history_path or self.history_rev_a.count() == 0:
            return
        rev_a = self.history_rev_a.currentData()
        rev_b = self.history_rev_b.currentData()
        self.start_task("Validando e comparando revisões…", self.show_history_diff,
                        git_history.compare, self.history_path, rev_a, rev_b)

    def show_history_diff(self, diff):
        self.history_diff.setPlainText(comparison.format_diff(diff, title="Comparação entre revisões"))
        self.statusBar().showMessage("Comparação concluída.")

    def commit_history(self):
        if not self.history_path or not self.git_commit_consent.isChecked():
            return
        msg = self.commit_message.text().strip()
        if not msg:
            return
        self.start_task("Registrando revisão local no Git…", self.history_committed,
                        self._commit_and_reload, self.history_path, msg)

    @staticmethod
    def _commit_and_reload(path, message):
        # Uma única tarefa: iniciar outra no retorno destruiria a thread em execução.
        commit = git_history.commit_preset(path, message)
        return commit, (path, git_history.history(path))

    def history_committed(self, result):
        commit_hash, loaded = result
        self.show_history(loaded)
        self.statusBar().showMessage(f"Revisão registrada localmente: {commit_hash[:12]}")

    @staticmethod
    def checked(tree):
        return frozenset(tree.topLevelItem(i).data(0, ROLE) for i in range(tree.topLevelItemCount())
                         if tree.topLevelItem(i).checkState(0) == CHECKED)

    def mark_apply(self, programs_group, checked):
        for index in range(self.apply_items.topLevelItemCount()):
            item = self.apply_items.topLevelItem(index)
            if isinstance(item.data(0, ROLE), (tuple, list)) == programs_group:
                item.setCheckState(0, CHECKED if checked else UNCHECKED)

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
            name = ALL_LABELS.get(change.key, f"Arquivo {change.key} (restauração integral)")
            status = change.status + (" — " + change.detail if change.detail else "")
            item = QTreeWidgetItem([name, display_value(change.key, change.current),
                                    display_value(change.key, change.desired), status])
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
            name = ALL_LABELS.get(item.key, f"Arquivo {item.key}")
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

    def start_task(self, label, callback, function, *args, progress=None, on_error=None):
        self.pages.setEnabled(False)
        self.statusBar().showMessage(label)
        if self.pages.currentWidget() is not self.loading:  # o diagnóstico tem tela própria
            self.busy.begin(label)
        self.task = Task(function, *args)
        if progress is not None:
            # O trabalho roda em outra thread; o sinal entrega as etapas à interface.
            self.task.progress.connect(progress)
            self.task.function = lambda *values, emit=self.task.progress.emit: function(*values, progress=emit)
        self.task.result.connect(callback)
        self.task.failed.connect(on_error or self.statusBar().showMessage)
        self.task.finished.connect(self.task_finished)
        self.task.start()

    def task_finished(self):
        self.pages.setEnabled(True)
        self.task.deleteLater()
        self.task = None
        self.busy.end()
        if self.pages.currentWidget() is not self.loading:
            self.focus_home()
        elif self.inventory is None:  # falhou: voltar já, com o erro no rodapé
            self.pages.setCurrentIndex(self.page_before_loading)
        else:
            self.loading.finish()
            QTimer.singleShot(READY_HOLD_MS, self, self.leave_loading)

    def leave_loading(self):
        if self.pages.currentWidget() is not self.loading or self.task is not None:
            return
        snapshot = self.loading.grab()
        self.pages.setCurrentIndex(self.page_before_loading)
        fade_over(self.pages, snapshot)
        self.focus_home()

    def focus_home(self):
        if self.pages.currentIndex() == 0:
            self.select.setFocus()  # foco inicial na ação principal, não no botão do menu

    def ask(self, title, text, button=None, option=None):
        """Diálogo com Cancelar como padrão; sem `button`, apenas um aviso."""
        box = QMessageBox(self)
        # O diálogo nativo do KDE ignora o botão padrão escolhido aqui.
        box.setOption(QMessageBox.Option.DontUseNativeDialog)
        box.setIcon(QMessageBox.Icon.Warning if button else QMessageBox.Icon.Information)
        box.setWindowTitle("Desinstalar")
        box.setTextFormat(Qt.TextFormat.PlainText)
        box.setText(title)
        box.setInformativeText(text)
        if option is not None:
            box.setCheckBox(option)
        if button is None:
            box.addButton("Fechar", QMessageBox.ButtonRole.RejectRole)
            box.exec()
            return False
        accept = box.addButton(button, QMessageBox.ButtonRole.AcceptRole)
        cancel = box.addButton("Cancelar", QMessageBox.ButtonRole.RejectRole)
        box.setDefaultButton(cancel)
        box.setEscapeButton(cancel)
        accept.setAutoDefault(False)
        cancel.setFocus()  # um Enter acidental não avança
        box.exec()
        if option is not None:
            option.setParent(None)  # senão ela é destruída com o diálogo, antes de ser lida
        return box.clickedButton() == accept

    def open_uninstall(self):
        try:
            if not uninstall.installed():
                self.ask("O Configurador não está instalado neste computador",
                         "Ele está sendo executado direto da pasta do projeto. Para removê-lo, apague essa pasta.")
                return
            names = uninstall.dependencies()
        except (Invalid, OSError, uninstall.subprocess.SubprocessError) as error:
            self.home_banner.announce(f"Não foi possível desinstalar: {error}", ok=False)
            return
        option = QCheckBox("Apagar também as dependências")
        option.setEnabled(bool(names))
        about = ("As dependências são: " + ", ".join(names) + ". Nenhum outro programa instalado precisa delas."
                 if names else "As dependências ficam, porque outros programas usam ou foram instaladas por você.")
        if not self.ask("Desinstalar o Configurador de Linux?",
                        about + "\n\nSeus presets, seus backups e as configurações já aplicadas são mantidos.",
                        "Continuar", option):
            return
        names = names if option.isChecked() else []
        if not self.ask("Confirma a desinstalação?",
                        "Será removido: " + ", ".join([uninstall.PACKAGE, *names])
                        + ".\n\nSua senha será pedida e o programa será fechado no final.", "Desinstalar"):
            return
        self.start_task("Desinstalando…", self.uninstalled, uninstall.remove, names,
                        on_error=lambda reason: self.home_banner.announce(reason, ok=False))

    def uninstalled(self, _):
        self.ask("Configurador desinstalado", "O programa será fechado agora.")
        QTimer.singleShot(0, QApplication.instance().quit)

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
        self.home_banner.hide()
        fill_cards(self)
        self.tree.clear()
        self.inventory = self.preset = self.update_target = None
        self.selection_mode.setText("Modo: nova captura")
        if self.pages.currentWidget() is not self.loading:
            self.page_before_loading = self.pages.currentIndex()
        self.loading.start()
        self.pages.setCurrentWidget(self.loading)
        reports = "progress" in inspect.signature(self.discover).parameters
        self.start_task("Consultando ambiente e bases locais…", self.display, self.discover,
                        QIcon.themeName(), app.font().toString(), len(app.screens()), app.platformName(),
                        progress=self.loading.advance if reports else None)
        self.pages.setEnabled(True)  # a tela de carregamento não tem controles e não deve ficar esmaecida

    def open_reference(self):
        if self.inventory is None or not self.inventory.environment.supported:
            self.statusBar().showMessage("Atualize o diagnóstico em um ambiente suportado antes de comparar.")
            return
        name, _ = QFileDialog.getOpenFileName(self, "Selecionar preset de referência", str(Path.home()), "Preset (*.json)")
        if name:
            self.start_task("Comparando diagnóstico com referência…", self.display,
                            self._compare_with_reference_file, Path(name))

    def _compare_with_reference_file(self, path):
        resolved = storage.load_resolved(path)
        baseline = references.from_preset(resolved.effective, name=f"Referência ({path.name})")
        references.compare_inventory(self.inventory, baseline=baseline)
        return self.inventory

    def display(self, result):
        # A comparação com referência redesenha a lista do mesmo inventário.
        marked = {}
        if result is self.inventory:
            marked = {item.data(0, ROLE): (item.checkState(0), item.checkState(3)) for item in self.items()}
        self.inventory = result
        fill_cards(self, result)
        self.tree.clear()
        env = result.environment
        tools = ", ".join(f"{tool}: {'sim' if available else 'ausente'}"
                          for tool, available in env.tools.items())
        self.report.setPlainText("\n".join([
            f"Distribuição: {env.distribution} / {env.architecture}",
            f"Desktop: {env.desktop} / {env.session} · Plasma: {env.plasma or 'não detectado'}",
            f"Somente neste diagnóstico: usuário {env.user}, pasta pessoal {env.home}",
            f"Ferramentas: {tools}", f"{len(result.preferences)} preferências; {len(result.packages)} pacotes.",
            references.format_report(result),
            "Repositório indica nome e versão encontrados nas bases locais, não prova de procedência.",
            "Apenas campos conhecidos são lidos. Revise nomes e imagens antes de compartilhar.",
            *result.warnings,
        ]))
        for key, value in result.preferences.items():
            mod = "kde" if ":" not in key else key.split(":", 1)[0]
            ref_st, ref_val = result.reference_status.get(key, ("sem_referencia", ""))
            suffix = (
                f" · difere do padrão ({ref_val})" if ref_st == "diferente_referencia"
                else " · igual ao padrão" if ref_st == "igual_referencia"
                else " · sem referência"
            )
            self.add_item(mod, key, ALL_LABELS.get(key, key), display_value(key, value),
                          MODULE_SPECS[mod].title + suffix)
        for name, package in sorted(result.packages.items(),
                                    key=lambda entry: (entry[1].repository is None, entry[1].repository or "", entry[0])):
            item = self.add_item("package", name, name, package.version,
                                 package.repository or ORIGINS[package.origin])
            if package.origin == "external":
                item.setCheckState(3, UNCHECKED)
            if result.explicit:
                if name in result.explicit:
                    item.setCheckState(0, CHECKED)
                else:
                    item.setData(0, DEPENDENCY, True)
        blocked = self.tree.blockSignals(True)
        for item in self.items():
            state = marked.get(item.data(0, ROLE))
            if state:
                item.setCheckState(0, state[0])
                if state[1] == CHECKED:
                    item.setCheckState(3, CHECKED)
        self.tree.blockSignals(blocked)
        self.tree.dependencies.setVisible(bool(result.explicit))
        self.tree.resizeColumnToContents(0)
        self.filter_items(self.filter.text())
        self.select.setEnabled(bool(self.tree.topLevelItemCount()) and env.supported)
        self.statusBar().showMessage("Diagnóstico concluído.")

    def add_item(self, group, key, title, value, origin):
        item = QTreeWidgetItem([title, value, origin])
        item.setData(0, ROLE, (group, key))
        item.setCheckState(0, UNCHECKED)
        if group == "package":
            self.tree.add(f"Programas · {origin}", item, collapsed=True)
        else:
            self.tree.add(SECTIONS[group], item)
        return item

    def items(self):
        return self.tree.entries()

    def filter_items(self, query):
        self.tree.filter(query)

    def compose(self, name=None):
        """Montar o preset da seleção revisada; sem `name`, vale o nome digitado agora."""
        profile = profile_slug(self.profile_name.text().strip() if name is None else name)
        if self.update_target is not None:
            # A recaptura mantém a base que o preset já tinha.
            _, _, previous = self.update_target
            preset, diff = comparison.recapture(self.inventory, self.selection, previous, profile=profile)
            return preset, comparison.format_diff(diff, title="Diferenças em relação ao preset anterior") + "\n\n"
        if profile is not None:
            return services.review_profile(self.inventory, self.selection, profile=profile), ""
        return services.review(self.inventory, self.selection), ""

    def review(self):
        prefs, progs, aur = set(), set(), set()
        for item in self.items():
            if item.checkState(0) != CHECKED:
                continue
            group, key = item.data(0, ROLE)
            (progs if group == "package" else prefs).add(key)
            if group == "package" and item.checkState(3) == CHECKED:
                aur.add(key)
        if not (prefs or progs):
            self.statusBar().showMessage("Selecione ao menos um item.")
            return
        self.selection = Selection(frozenset(prefs), frozenset(progs), frozenset(aur))
        try:
            self.preset, diff_block = self.compose()
        except Invalid as error:
            self.statusBar().showMessage(str(error))
            return
        self.review_banner.hide()
        summary = {**self.preset, "resources": {
            digest: {"media_type": asset["media_type"], "conteúdo": "Imagem incluída no JSON"}
            for digest, asset in self.preset["resources"].items()}}
        self.preview.setPlainText(diff_block + json.dumps(summary, ensure_ascii=False, indent=2))
        self.thumbnail.clear()
        for asset in self.preset["resources"].values():
            image = decode(base64.b64decode(asset["base64"]), thumbnail=True)
            self.thumbnail.setPixmap(QPixmap.fromImage(image))
        self.update_btn.setVisible(self.update_target is not None)
        self.consent.setChecked(False)
        self._sync_review_buttons()
        self.pages.setCurrentIndex(2)
        self.statusBar().showMessage("Usuário e pasta pessoal não integram a exportação.")

    def update_existing(self):
        if self.preset is None or self.update_target is None or not self.consent.isChecked():
            return
        path, expected_bytes, _ = self.update_target
        self.review_banner.hide()
        try:
            self.preset, _ = self.compose()
        except Invalid as error:
            self.save_failed(str(error))
            return
        self.start_task("Atualizando preset original após revisão…", self.updated,
                        storage.update, path, expected_bytes, self.preset, on_error=self.save_failed)

    def updated(self, _):
        if self.update_target is not None:
            path, _, _ = self.update_target
            doc, raw = storage.load_raw(path)
            self.update_target = (path, raw, doc)
        self.finish_saving("Preset atualizado neste computador (sem commit automático no Git).")

    def save_as(self):
        if self.preset is None or not self.consent.isChecked():
            return
        self.review_banner.hide()
        try:
            preset, _ = self.compose()
        except Invalid as error:
            self.save_failed(str(error))
            return
        suggested = self.profile_name.text().strip() or "preset"
        name, _ = QFileDialog.getSaveFileName(
            self, "Exportar como arquivo novo", str(Path.home() / f"{suggested}.json"), "Preset (*.json)",
            options=QFileDialog.Option.DontConfirmOverwrite)
        if not name:
            self.save_failed("Exportação cancelada.")
            return
        chosen = Path(name if name.endswith(".json") else name + ".json")
        path = free_path(chosen)
        if path != chosen and self.profile_name.text().strip():
            try:
                preset, _ = self.compose(path.stem)  # o nome interno acompanha o número
            except Invalid as error:
                self.save_failed(str(error))
                return
        base = preset.get("base")
        if base and not (path.parent / base).is_file():
            self.save_failed(f"Este preset depende de “{base}”: salve na mesma pasta que ele.")
            return
        self.preset = preset
        note = f" (já existia {chosen.name})" if path != chosen else ""
        self.start_task("Exportando…", lambda _: self.finish_saving(f"Preset salvo em {path}{note}"),
                        storage.export, path, preset, on_error=self.save_failed)

    def save_failed(self, reason):
        """Permanecer na revisão para permitir a correção."""
        self.review_banner.announce(f"O preset não foi salvo. {reason}", ok=False)
        self.statusBar().showMessage("Preset não salvo.")

    def finish_saving(self, message):
        self.consent.setChecked(False)
        self.profile_name.clear()
        self.pages.setCurrentIndex(0)
        self.home_banner.announce(message)
        self.statusBar().showMessage(message)


def main():
    if os.geteuid() == 0:
        print("Execute como usuário comum.", file=sys.stderr)
        return 1
    app = QApplication(sys.argv)
    # O Plasma associa a janela ao atalho instalado por este nome.
    app.setDesktopFileName("org.configuradorlinux.Application")
    app.setWindowIcon(app_icon())
    window = Window()
    window.show()
    return app.exec()
