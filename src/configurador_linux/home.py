"""Tela inicial: menu lateral, resumo na metade superior e diagnóstico na inferior."""

from PySide6.QtCore import Qt
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QFrame, QGridLayout, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

# Somente cores da paleta, para acompanhar os temas claro e escuro do sistema.
STYLE = """
#sidebar { background: palette(base); border-right: 1px solid palette(mid); }
#sidebar QPushButton {
    text-align: left; padding: 8px 10px; border: none; border-radius: 6px; background: transparent;
}
#sidebar QPushButton:hover { background: palette(button); }
#sidebar QPushButton:focus { border: 1px solid palette(highlight); }
#sidebar QPushButton#primary { background: palette(highlight); color: palette(highlighted-text); font-weight: bold; }
#sidebar QPushButton:disabled { color: palette(mid); background: transparent; }
#appName { font-size: 17px; font-weight: bold; }
#section { font-size: 11px; font-weight: bold; padding: 10px 10px 2px 10px; }
#title { font-size: 22px; font-weight: bold; }
#card { background: palette(base); border: 1px solid palette(mid); border-radius: 8px; }
#cardValue { font-size: 18px; font-weight: bold; }
"""

CARDS = (("system", "Sistema"), ("desktop", "Plasma"), ("preferences", "Preferências"), ("packages", "Pacotes"))


def _label(text, name="", wrap=False):
    label = QLabel(text)
    label.setObjectName(name)
    label.setWordWrap(wrap)
    return label


def build_home(window, report):
    """Montar a tela inicial e guardar em `window` os botões usados pelo restante da interface."""
    page = QWidget()
    page.setStyleSheet(STYLE)
    root = QHBoxLayout(page)
    root.setContentsMargins(0, 0, 0, 0)
    root.setSpacing(0)

    sidebar = QFrame()
    sidebar.setObjectName("sidebar")
    sidebar.setFixedWidth(250)
    menu = QVBoxLayout(sidebar)
    menu.setContentsMargins(10, 16, 10, 12)
    menu.setSpacing(2)
    menu.addWidget(_label("Configurador de Linux", "appName"))
    root.addWidget(sidebar)

    def section(text):
        menu.addWidget(_label(text, "section"))

    def entry(text, icon, slot, tip, name=""):
        button = QPushButton(QIcon.fromTheme(icon), text)
        button.setObjectName(name)
        button.setToolTip(tip)
        button.setCursor(Qt.CursorShape.PointingHandCursor)
        button.clicked.connect(slot)
        menu.addWidget(button)
        return button

    section("SALVAR")
    window.select = entry("Selecionar itens →", "document-save", window.start_new_capture,
                          "Escolher o que entra em um preset novo", "primary")
    window.recapture_btn = entry("Atualizar preset existente…", "document-edit", window.open_recapture,
                                 "Comparar um preset salvo com o sistema atual")
    section("APLICAR")
    entry("Importar para aplicar…", "document-open", window.open_preset,
          "Abrir um preset, conferir a prévia e aplicar")
    entry("Recuperar backup…", "edit-undo", window.open_backups, "Desfazer uma aplicação anterior")
    section("FERRAMENTAS")
    window.reference_btn = entry("Comparar com referência…", "kompare", window.open_reference,
                                 "Marcar o que difere de um preset usado como base")
    window.history_btn = entry("Histórico Git…", "view-history", window.open_history,
                               "Ver e registrar versões de um preset")
    menu.addStretch(1)
    window.refresh = entry("Atualizar diagnóstico", "view-refresh", window.scan, "Ler o sistema novamente")

    content = QVBoxLayout()
    content.setContentsMargins(20, 18, 20, 14)
    content.setSpacing(12)
    root.addLayout(content, 1)

    top = QVBoxLayout()
    top.setSpacing(12)
    top.addWidget(_label("Visão geral", "title"))
    top.addWidget(_label("Salve as configurações deste computador em um preset ou aplique um preset existente. "
                         "Nada é alterado sem a sua autorização.", wrap=True))
    grid = QGridLayout()
    grid.setSpacing(10)
    window.cards = {}
    for position, (key, caption) in enumerate(CARDS):
        card = QFrame()
        card.setObjectName("card")
        box = QVBoxLayout(card)
        box.setContentsMargins(14, 10, 14, 10)
        box.addWidget(_label(caption))
        value = _label("—", "cardValue", wrap=True)
        box.addWidget(value)
        window.cards[key] = value
        grid.addWidget(card, position // 2, position % 2)
    grid.setColumnStretch(0, 1)
    grid.setColumnStretch(1, 1)
    top.addLayout(grid)
    top.addStretch(1)

    bottom = QVBoxLayout()
    bottom.addWidget(_label("Diagnóstico do ambiente", "section"))
    bottom.addWidget(report, 1)

    # Metades iguais: o diagnóstico começa no meio da janela.
    for half in (top, bottom):
        holder = QWidget()
        half.setContentsMargins(0, 0, 0, 0)
        holder.setLayout(half)
        policy = holder.sizePolicy()
        policy.setVerticalPolicy(policy.Policy.Ignored)
        holder.setSizePolicy(policy)
        content.addWidget(holder, 1)
    return page


def fill_cards(window, inventory=None):
    """Preencher o resumo; sem inventário, limpar."""
    if inventory is None:
        values = dict.fromkeys(window.cards, "—")
    else:
        env = inventory.environment
        values = {"system": f"{env.distribution} · {env.architecture}",
                  "desktop": f"{env.plasma or 'não detectado'} · {env.session}",
                  "preferences": str(len(inventory.preferences)),
                  "packages": str(len(inventory.packages))}
    for key, value in values.items():
        window.cards[key].setText(value)
