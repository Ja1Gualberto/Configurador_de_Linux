"""Telas do fluxo de instalação; as regras ficam em programs.py."""

import functools

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QFrame, QHBoxLayout, QHeaderView, QLabel, QPlainTextEdit, QPushButton, QTabWidget,
    QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget,
)

from . import programs
from .home import STYLE, page_header

CARDS = (("batch", "Neste lote"), ("waiting", "Próximos lotes"), ("done", "Instalados agora"),
         ("present", "Já no computador"), ("attention", "Precisam de atenção"))
GROUPS = (("batch", "Serão instalados neste lote", True), ("attention", "Precisam de atenção", True),
          ("aur", "Do AUR, revisados um a um", True), ("done", "Instalados agora", False),
          ("waiting", "Próximos lotes", False), ("present", "Já no computador", False))


def notes(layout):
    field = QPlainTextEdit()
    field.setReadOnly(True)
    layout.addWidget(field)
    return field


class PackageWorkflow:
    def __init__(self, window):
        self.host = window
        self.plan = self.recipe = self.artifact = None
        self.records, self.dependency_records, self.errors = {}, (), {}
        self.request, self.installed_now = None, {}
        self.mirrors_done, self.mirror_notes = False, []
        self.preference_keys = frozenset()

        self._build_page(window)

        self.recipe_index = window.pages.count()
        page = window.page("AUR — revise todos os arquivos da receita")
        self.recipe_text = notes(page)
        self.allow_build = QCheckBox("Revisei a receita e autorizo executar seu código com minha conta, sem root.")
        page.addWidget(self.allow_build)
        row = QHBoxLayout()
        page.addLayout(row)
        window.button(row, "← Descartar revisão", self.back)
        self.build_btn = window.button(row, "Construir sem instalar", self.build)
        self.allow_build.toggled.connect(self.build_btn.setEnabled)

        self.artifact_index = window.pages.count()
        page = window.page("AUR — confira o artefato antes de pedir autorização administrativa")
        self.artifact_text = notes(page)
        self.allow_aur = QCheckBox("Autorizo instalar somente o artefato identificado abaixo.")
        page.addWidget(self.allow_aur)
        row = QHBoxLayout()
        page.addLayout(row)
        window.button(row, "← Descartar artefato", self.back)
        self.install_aur_btn = window.button(row, "Autorizar instalação AUR…", self.install_aur)
        self.allow_aur.toggled.connect(self.install_aur_btn.setEnabled)

    def _build_page(self, window):
        self.index = window.pages.count()
        content = QWidget()
        content.setStyleSheet(STYLE)
        window.pages.addWidget(content)
        page = QVBoxLayout(content)
        header = page_header(
            "Instalar programas",
            "Confira o que será instalado. Nada muda no computador antes da sua autorização.",
            ("← Seleção", lambda: window.pages.setCurrentIndex(window.apply_index)),
            ("Gerar prévia das preferências →", self.next))
        _, self.next_btn = header.findChildren(QPushButton)
        page.addWidget(header)

        row = QHBoxLayout()
        page.addLayout(row)
        self.cards = {}
        for key, title in CARDS:
            card = QFrame()
            card.setObjectName("card")
            box = QVBoxLayout(card)
            caption = QLabel(title)
            caption.setWordWrap(True)
            box.addWidget(caption)
            value = QLabel("—")
            value.setObjectName("cardValue")
            box.addWidget(value)
            row.addWidget(card, 1)
            self.cards[key] = value

        self.notice = QLabel()
        self.notice.setWordWrap(True)
        page.addWidget(self.notice)

        tabs = QTabWidget()
        self.items = QTreeWidget()
        self.items.setHeaderLabels(["Programa", "Situação"])
        self.items.setUniformRowHeights(True)
        self.items.header().setSectionResizeMode(0, QHeaderView.ResizeMode.Interactive)
        self.items.setColumnWidth(0, 320)
        tabs.addTab(self.items, "Programas")
        self.summary = QPlainTextEdit()
        self.summary.setReadOnly(True)
        tabs.addTab(self.summary, "Relatório em texto")
        page.addWidget(tabs, 1)

        self.official_box = QFrame()
        self.official_box.setObjectName("card")
        row = QHBoxLayout(self.official_box)
        self.allow_official = QCheckBox()
        row.addWidget(self.allow_official, 1)
        self.install_official_btn = window.button(row, "Instalar este lote…", self.official)
        page.addWidget(self.official_box)

        self.aur_box = QFrame()
        self.aur_box.setObjectName("card")
        row = QHBoxLayout(self.aur_box)
        row.addWidget(QLabel("Programa do AUR:"))
        self.aur_names = QComboBox()
        row.addWidget(self.aur_names, 1)
        self.fetch_btn = window.button(row, "Obter receita com yay para revisão…", self.fetch)
        page.addWidget(self.aur_box)

        self.allow_official.toggled.connect(self.update_buttons)
        self.aur_names.currentTextChanged.connect(self.update_buttons)

    def fill_overview(self):
        """Contagens e lista agrupada por situação, a partir dos resultados atuais."""
        aur = {item.name for item in self.plan.items if item.status == "aur"}
        groups = {key: [] for key, *_ in GROUPS}
        for item in self.records.values():
            key = {"aguarda decisão": "aur" if item.name in aur else "batch", "próximo lote": "waiting",
                   "concluído": "done", "já conforme": "present"}.get(item.status, "attention")
            groups[key].append(item)
        for key, _ in CARDS:
            self.cards[key].setText(str(len(groups[key])))
        self.items.clear()
        # O tema do KDE anima a abertura e, ao preencher a tela recém-aberta, os itens ficam sem pintura.
        self.items.setAnimated(False)
        for key, title, expanded in GROUPS:
            if not groups[key]:
                continue
            section = QTreeWidgetItem(self.items, [f"{title} ({len(groups[key])})"])
            section.setFirstColumnSpanned(True)
            for item in groups[key]:
                entry = QTreeWidgetItem(section, [item.name, f"{item.status} — {item.detail}"])
                entry.setToolTip(1, item.detail)
            section.setExpanded(expanded)
        if self.plan.transaction:
            section = QTreeWidgetItem(
                self.items, [f"Pacotes da transação, com dependências ({len(self.plan.transaction)})"])
            section.setFirstColumnSpanned(True)
            for repo, name, version in self.plan.transaction:
                kind = "Atualizar" if name in self.plan.upgrades else "Instalar"
                QTreeWidgetItem(section, [name, f"{kind} {version} de {repo}"])
        notes = [*self.plan.warnings, *self.mirror_notes, *(f"{key}: {error}" for key, error in self.errors.items())]
        if self.preference_keys and not programs.can_apply_settings(self.records.values(), self.errors):
            notes.append("As preferências ficam bloqueadas enquanto houver programa selecionado não confirmado. "
                         "Para continuar sem ele, volte à seleção e desmarque-o.")
        self.notice.setText("\n".join(notes))
        self.notice.setVisible(bool(notes))
        mirrors = "" if self.mirrors_done else "Antes, escolher os mirrors mais rápidos. "
        self.allow_official.setText(f"{mirrors}Autorizo os {len(self.plan.transaction)} pacotes desta "
                                    "transação, incluindo atualizações.")
        self.official_box.setVisible(bool(groups["batch"]))
        self.aur_box.setVisible(bool(aur))

    def start(self, preset, selected, preferences):
        self.preference_keys = preferences
        self.request = (preset, selected)
        self.installed_now = {}
        self.mirrors_done, self.mirror_notes = False, []  # uma vez por preset
        self.host.start_task("Consultando pacman sem alterar o sistema…", self.show_plan,
                             programs.make_plan, self.host.destination, preset, selected)

    def show_plan(self, plan):
        self.plan = plan
        self.records = {item.name: programs.Program(item.name, "aguarda decisão", item.detail)
                        if item.status in ("oficial", "aur") else item for item in plan.items}
        self.records.update(self.installed_now)  # resultados de lotes anteriores
        self.dependency_records = ()
        self.errors = {}
        self.allow_official.setChecked(False)
        self.aur_names.clear()
        self.aur_names.addItems([item.name for item in plan.items if item.status == "aur"])
        self.back()
        self.host.statusBar().showMessage("Consulta concluída. Confira antes de autorizar.")

    def back(self):
        self.recipe = self.artifact = None
        self.host.pages.setCurrentIndex(self.index)
        self.render()

    def render(self):
        lines = [*self.plan.warnings, "Seleção do preset:"]
        lines.extend(f"  {item.name}: {item.status} — {item.detail}" for item in self.records.values())
        if self.plan.transaction:
            lines.extend(("", "Transação oficial (bases locais, sem sincronizar; não há rollback automático):"))
            lines.extend(f"  {'Atualizar' if name in self.plan.upgrades else 'Instalar'} {repo}/{name} {version}"
                         for repo, name, version in self.plan.transaction)
        if self.dependency_records:
            lines.extend(("", "Verificação da transação (incluindo dependências e atualizações):"))
            lines.extend(f"  {item.name}: {item.status} — {item.detail}" for item in self.dependency_records)
        lines.extend(f"\n{item}: {error}" for item, error in self.errors.items())
        if self.preference_keys and not programs.can_apply_settings(self.records.values(), self.errors):
            lines.extend(("", "Preferências bloqueadas enquanto houver programa selecionado não confirmado.",
                          "Volte à seleção para excluir explicitamente um programa, se quiser continuar sem ele."))
        self.summary.setPlainText("\n".join(lines))
        self.fill_overview()
        self.update_buttons()

    def update_buttons(self, *_):
        pending = self.plan and any(self.records[item.name].status == "aguarda decisão"
                                    for item in self.plan.items if item.status == "oficial")
        self.install_official_btn.setEnabled(bool(pending) and self.allow_official.isChecked())
        item = self.records.get(self.aur_names.currentText())
        self.fetch_btn.setEnabled(bool(item and item.status != "concluído"))
        self.next_btn.setEnabled(bool(self.preference_keys) and
                                 programs.can_apply_settings(self.records.values(), self.errors))

    def official(self):
        if not self.allow_official.isChecked() or not self.install_official_btn.isEnabled():
            return
        label = ("Aguardando PolicyKit/pacman. Não interrompa a transação…" if self.mirrors_done else
                 "Aguardando autorização, escolhendo mirrors e instalando. Não interrompa…")
        self.host.start_task(label, self.official_done, functools.partial(
            programs.install_official, mirrors=not self.mirrors_done, notes=self.mirror_notes), self.plan)

    def official_done(self, result):
        records, warning = result
        self.mirrors_done = self.mirrors_done or not warning
        self.dependency_records = records
        expected = {item.name for item in self.plan.items if item.status == "oficial"}
        done = {item.name: item for item in records if item.name in expected}
        self.records.update(done)
        if warning:
            self.errors["Pacman"] = warning
        self.allow_official.setChecked(False)
        self.render()
        self.host.statusBar().showMessage("Confira o relatório do pacman.")
        if not warning and any(item.status == "próximo lote" for item in self.plan.items):
            self.installed_now.update(done)
            # A tarefa atual precisa terminar antes de preparar o lote seguinte.
            QTimer.singleShot(0, self.host, self.prepare_next_batch)

    def prepare_next_batch(self):
        if self.host.task is not None:
            QTimer.singleShot(50, self.host, self.prepare_next_batch)
            return
        preset, selected = self.request
        self.host.start_task("Lote instalado. Preparando o próximo…", self.show_plan,
                             programs.make_plan, self.host.destination, preset, selected)

    def fetch(self):
        name = self.aur_names.currentText()
        if self.fetch_btn.isEnabled():
            self.host.start_task("Baixando somente a receita e lendo os arquivos do commit…",
                                 self.show_recipe, programs.fetch_recipe, name)

    def show_recipe(self, recipe):
        self.recipe = recipe
        self.recipe_text.setPlainText(
            f"AUR: {programs.AUR_URL}/packages/{recipe.name}\n"
            f"Commit: {recipe.commit}\nVersão da receita obtida: {recipe.version}\n"
            "Arquivos e código da receita abaixo. A construção pode baixar fontes e executar código\n"
            "com os acessos da sua conta, mesmo sem root; isto NÃO é uma sandbox.\n"
            + "".join(f"\n==== {path} ({mode:04o}) ====\n{content}\n" for path, mode, content in recipe.files))
        self.allow_build.setChecked(False)
        self.build_btn.setEnabled(False)
        self.host.pages.setCurrentIndex(self.recipe_index)
        self.host.statusBar().showMessage("Confira a origem, a versão e todo o código antes de autorizar.")

    def build(self):
        if self.recipe and self.allow_build.isChecked():
            self.host.start_task("Construindo como usuário comum; nenhuma instalação foi pedida…",
                                 self.show_artifact, programs.build_recipe, self.recipe)

    def show_artifact(self, artifact):
        self.artifact = artifact
        details = [f"{artifact.recipe.name} {artifact.recipe.version}", f"Commit: {artifact.recipe.commit}",
                   f"SHA-256 do artefato: {artifact.digest}",
                   "Dependências que já precisam estar instaladas: " + (", ".join(artifact.dependencies) or "nenhuma"),
                   "Arquivos revisáveis (metadados auxiliares não são instalados):", *artifact.paths]
        self.artifact_text.setPlainText("\n".join(details))
        self.allow_aur.setChecked(False)
        self.install_aur_btn.setEnabled(False)
        self.host.pages.setCurrentIndex(self.artifact_index)
        self.host.statusBar().showMessage("Construção concluída. Nenhuma instalação foi realizada.")

    def install_aur(self):
        if self.artifact and self.allow_aur.isChecked():
            self.host.start_task("Aguardando autorização específica e verificação do artefato…",
                                 self.aur_done, programs.install_aur, self.artifact)

    def aur_done(self, result):
        item, warning = result
        self.records[item.name] = item
        if warning:
            self.errors[item.name] = warning
        else:
            self.errors.pop(item.name, None)
        self.back()
        self.host.statusBar().showMessage("Confira o resultado da instalação AUR.")

    def next(self):
        if self.next_btn.isEnabled():
            self.host.plan_preferences(self.preference_keys, tuple(self.records.values()))
