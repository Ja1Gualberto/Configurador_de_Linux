"""Lista de seleção em seções, com marcação em grupo."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QCheckBox, QTreeWidget, QTreeWidgetItem

CHECKED = Qt.CheckState.Checked
UNCHECKED = Qt.CheckState.Unchecked
PARTIAL = Qt.CheckState.PartiallyChecked
DEPENDENCY = Qt.ItemDataRole.UserRole + 2  # item que só aparece a pedido

SECTIONS = {
    "kde": "Aparência", "login": "Aparência",
    "shell": "Área de trabalho e janelas", "windows": "Área de trabalho e janelas",
    "workspace": "Área de trabalho e janelas",
    "input": "Teclado e atalhos",
    "display": "Monitores e áudio", "audio": "Monitores e áudio",
    "dolphin": "Aplicativos", "default_apps": "Aplicativos", "apps": "Aplicativos",
}


def _state(items):
    checked = sum(item.checkState(0) == CHECKED for item in items)
    return UNCHECKED if not checked else CHECKED if checked == len(items) else PARTIAL


class SelectionTree(QTreeWidget):
    """Seções no primeiro nível e itens selecionáveis no segundo.

    As caixas de seção e a geral agem somente sobre o que o filtro está mostrando.
    """

    def __init__(self):
        super().__init__()
        self.sections = {}
        self.query = ""
        self.dependencies = QCheckBox("Mostrar também as dependências (instaladas automaticamente pelo sistema)")
        self.dependencies.toggled.connect(lambda _: self.filter(self.query))
        self.dependencies.hide()
        self.master = QCheckBox("Marcar tudo")
        self.master.setTristate(True)
        self.master.clicked.connect(self._toggle_all)
        self.itemChanged.connect(self._changed)

    def clear(self):
        super().clear()
        self.sections = {}
        self.refresh()

    def add(self, title, item, *, collapsed=False):
        section = self.sections.get(title)
        if section is None:
            section = self.sections[title] = QTreeWidgetItem([title])
            self.addTopLevelItem(section)
            section.setFirstColumnSpanned(True)
            section.setData(0, Qt.ItemDataRole.UserRole + 1, collapsed)
            section.setExpanded(not collapsed)
            font = section.font(0)
            font.setBold(True)
            section.setFont(0, font)
        section.addChild(item)

    def entries(self, section=None, visible=False):
        for parent in [section] if section else self.sections.values():
            for index in range(parent.childCount()):
                item = parent.child(index)
                if not (visible and item.isHidden()):
                    yield item

    def filter(self, query):
        self.query = query.casefold()
        for section in self.sections.values():
            found = False
            for item in self.entries(section):
                hidden = (self.query not in item.text(0).casefold()
                          or bool(item.data(0, DEPENDENCY)) and not self.dependencies.isChecked())
                item.setHidden(hidden)
                found = found or not hidden
            section.setHidden(not found)
            section.setExpanded(bool(self.query) or not section.data(0, Qt.ItemDataRole.UserRole + 1))
        self.refresh()

    def refresh(self):
        """Atualizar contagens e o estado das caixas de grupo."""
        blocked = self.blockSignals(True)
        shown = []
        for title, section in self.sections.items():
            visible = list(self.entries(section, visible=True))
            shown += visible
            section.setText(0, f"{title} ({len(visible)})")
            if visible:
                section.setCheckState(0, _state(visible))
        self.blockSignals(blocked)
        self.master.setText(f"Marcar os {len(shown)} itens filtrados" if self.query else
                            f"Marcar tudo ({len(shown)} itens)")
        self.master.setCheckState(_state(shown))
        self.master.setEnabled(bool(shown))
        self.viewport().update()

    def _set(self, items, state):
        blocked = self.blockSignals(True)
        for item in items:
            item.setCheckState(0, state)
        self.blockSignals(blocked)
        self.refresh()

    def _toggle_all(self):
        shown = [item for item in self.entries(visible=True)]
        # O clique já mudou a caixa; decidir pelo estado real dos itens.
        self._set(shown, UNCHECKED if _state(shown) == CHECKED else CHECKED)

    def _changed(self, item, column):
        if column:
            return
        if item.parent() is None:
            state = item.checkState(0)
            if state != PARTIAL:
                self._set(list(self.entries(item, visible=True)), state)
        else:
            self.refresh()
