"""Tela inicial: menu lateral recolhível, resumo no topo e diagnóstico no restante."""

from pathlib import Path

from PySide6.QtCore import QEasingCurve, QEvent, QPropertyAnimation, Qt, QTimer, QVariantAnimation
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (
    QFrame, QGraphicsOpacityEffect, QGridLayout, QHBoxLayout, QLabel, QProgressBar, QPushButton, QSizePolicy,
    QStyle, QVBoxLayout, QWidget,
)

# Somente cores da paleta, para acompanhar os temas claro e escuro do sistema.
STYLE = """
#sidebar { background: palette(base); border-right: 1px solid palette(mid); }
#sidebar QPushButton {
    text-align: left; padding: 8px 10px; border: none; border-radius: 6px; background: transparent;
}
#sidebar QPushButton:hover { background: palette(button); }
#sidebar QPushButton:focus { border: 1px solid palette(highlight); }
#sidebar QPushButton#primary { background: palette(highlight); color: palette(highlighted-text); font-weight: bold; }
#sidebar QPushButton:checked { background: palette(button); }
#sidebar QPushButton:disabled { color: palette(mid); background: transparent; }
#appName { font-size: 16px; font-weight: bold; }
#section { font-size: 11px; font-weight: bold; padding: 10px 10px 2px 10px; }
#title { font-size: 22px; font-weight: bold; }
#card { background: palette(base); border: 1px solid palette(mid); border-radius: 8px; }
#cardValue { font-size: 18px; font-weight: bold; }
"""

EXPANDED, COLLAPSED = 284, 56

CARDS = (("system", "Sistema"), ("desktop", "Plasma"), ("preferences", "Preferências"), ("packages", "Pacotes"))


def app_icon():
    return QIcon(str(Path(__file__).with_name("icon.svg")))


def logo(size):
    label = QLabel()
    label.setPixmap(app_icon().pixmap(size, size))
    label.setFixedSize(size, size)
    return label


def _label(text, name="", wrap=False):
    label = QLabel(text)
    label.setObjectName(name)
    label.setWordWrap(wrap)
    return label


class Sidebar(QFrame):
    """Menu que encolhe até restarem os ícones, sem mudar a posição vertical deles."""

    def __init__(self):
        super().__init__()
        self.setObjectName("sidebar")
        self.setFixedWidth(EXPANDED)
        self.collapsed = False
        self.texts = []  # (widget, texto exibido quando expandido)
        self.animation = QVariantAnimation(self)
        self.animation.setDuration(220)
        self.animation.setEasingCurve(QEasingCurve.Type.InOutCubic)
        self.animation.valueChanged.connect(self.setFixedWidth)
        self.animation.finished.connect(self._finished)
        self.menu = QVBoxLayout(self)
        self.menu.setContentsMargins(10, 12, 10, 12)
        self.menu.setSpacing(2)

        header = QHBoxLayout()
        self.menu.addLayout(header)
        self.toggle = self._button("application-menu", QStyle.StandardPixmap.SP_TitleBarUnshadeButton)
        self.toggle.setFixedWidth(COLLAPSED - 20)
        self.toggle.clicked.connect(self.flip)
        header.addWidget(self.toggle)
        self.logo = logo(28)
        header.addWidget(self.logo)
        header.addWidget(self._text(_label("Configurador de Linux", "appName")), 1)
        self._describe()

    def _button(self, icon, fallback, name=""):
        button = QPushButton()
        button.setIcon(QIcon.fromTheme(icon, self.style().standardIcon(fallback)))
        button.setObjectName(name)
        button.setCursor(Qt.CursorShape.PointingHandCursor)
        button.setMinimumWidth(1)  # o texto pode ser cortado durante a transição
        return button

    def _text(self, widget):
        self.texts.append((widget, widget.text()))
        if isinstance(widget, QLabel):
            widget.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        return widget

    def section(self, text):
        label = self._text(_label(text, "section"))
        self.menu.addWidget(label)
        label.ensurePolished()
        label.setFixedHeight(label.sizeHint().height())

    def entry(self, text, icon, fallback, slot, tip, name=""):
        button = self._button(icon, fallback, name)
        button.setText(text)
        button.setAccessibleName(text)
        button.setToolTip(f"{text.rstrip(' →…')}: {tip[0].lower()}{tip[1:]}")
        button.clicked.connect(slot)
        self.menu.addWidget(self._text(button))
        return button

    def set_text(self, widget, text):
        """Trocar o texto de um item, mantendo-o oculto enquanto o menu está recolhido."""
        self.texts = [(item, text if item is widget else old) for item, old in self.texts]
        widget.setText("" if self.collapsed else text)

    def advanced(self):
        """Grupo fechado por padrão para as ferramentas pouco usadas; devolve a função que inclui itens."""
        button = self.entry("Avançado  ▸", "configure", QStyle.StandardPixmap.SP_FileDialogListView,
                            lambda: None, "Mostrar ou esconder ferramentas pouco usadas")
        button.setCheckable(True)
        button.setAccessibleName("Avançado")
        group = QWidget()
        layout = QVBoxLayout(group)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(2)
        group.setVisible(False)
        self.menu.addWidget(group)

        def toggle(opened):
            group.setVisible(opened)
            self.set_text(button, f"Avançado  {'▾' if opened else '▸'}")

        button.toggled.connect(toggle)
        self.advanced_button, self.advanced_group = button, group

        def add(*args):
            item = self.entry(*args)
            layout.addWidget(item)  # move o item recém-criado para dentro do grupo
            return item

        return add

    def _describe(self):
        text = "Expandir menu" if self.collapsed else "Recolher menu"
        self.toggle.setToolTip(text)
        self.toggle.setAccessibleName(text)

    def flip(self):
        self.collapsed = not self.collapsed
        self._describe()
        self.logo.setVisible(not self.collapsed)
        if not self.collapsed:
            for widget, text in self.texts:
                widget.setText(text)
        self.animation.stop()
        self.animation.setStartValue(self.width())
        self.animation.setEndValue(COLLAPSED if self.collapsed else EXPANDED)
        self.animation.start()

    def _finished(self):
        if self.collapsed:
            for widget, _ in self.texts:
                widget.setText("")


HEADER_STYLE = """
#title { font-size: 20px; font-weight: bold; }
QPushButton { padding: 8px 16px; }
QPushButton#primary { background: palette(highlight); color: palette(highlighted-text); font-weight: bold;
    border: none; border-radius: 6px; }
QPushButton#primary:disabled { background: palette(button); color: palette(mid); }
"""


# Etapas de um preset novo. Exportar é a conclusão da revisão, não uma tela própria.
FLOW = ("Diagnóstico", "Seleção", "Revisão e exportação")


class StepBar(QWidget):
    """Barra preenchida até a etapa atual, com o nome de cada etapa sob o seu trecho."""

    def __init__(self, step):
        super().__init__()
        self.step = step  # contada a partir de 1
        self.setMaximumWidth(620)
        self.setStyleSheet(LOADING_STYLE)
        self.setAccessibleName(f"Etapa {step} de {len(FLOW)}: {FLOW[step - 1]}")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)
        self.bar = QProgressBar()
        self.bar.setRange(0, len(FLOW) * 100)
        self.bar.setValue(step * 100)
        self.bar.setTextVisible(False)
        layout.addWidget(self.bar)
        names = QHBoxLayout()
        names.setSpacing(0)
        layout.addLayout(names)
        for number, name in enumerate(FLOW, 1):
            label = _label(f"✓ {name}" if number < step else f"{number}. {name}",
                           "current" if number == step else "")
            label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            label.setEnabled(number <= step)
            names.addWidget(label, 1)
        self.animation = QPropertyAnimation(self.bar, b"value", self)
        self.animation.setDuration(450)
        self.animation.setEasingCurve(QEasingCurve.Type.OutCubic)

    def showEvent(self, event):
        # Ao entrar na tela, o trecho da etapa atual se preenche.
        self.animation.stop()
        self.animation.setStartValue((self.step - 1) * 100)
        self.animation.setEndValue(self.step * 100)
        self.animation.start()
        super().showEvent(event)


def page_header(title, explanation, back, forward, step=0):
    """Cabeçalho com voltar à esquerda, avançar à direita e a explicação da tela. Os botões são (texto, ação).

    Com `step`, a barra de etapas ocupa o lugar do título.
    """
    header = QWidget()
    header.setStyleSheet(HEADER_STYLE)
    layout = QVBoxLayout(header)
    layout.setContentsMargins(0, 0, 0, 4)
    row = QHBoxLayout()
    layout.addLayout(row)
    for (text, slot), name in ((back, ""), (forward, "primary")):
        button = QPushButton(text)
        button.setObjectName(name)
        button.clicked.connect(slot)
        row.addWidget(button)
        if not name:
            if step:
                row.addStretch(1)
                row.addWidget(StepBar(step), 6)
                row.addStretch(1)
            else:
                heading = _label(title, "title", wrap=True)
                heading.setAlignment(Qt.AlignmentFlag.AlignCenter)
                row.addWidget(heading, 1)
    note = _label(explanation, wrap=True)
    note.setAlignment(Qt.AlignmentFlag.AlignCenter)
    layout.addWidget(note)
    return header


LOADING_STYLE = """
#title { font-size: 22px; font-weight: bold; }
QProgressBar { border: none; border-radius: 5px; background: palette(base); max-height: 10px; min-height: 10px; }
QProgressBar::chunk { border-radius: 5px; background: palette(highlight); }
#current { font-weight: bold; }
"""


class LoadingScreen(QWidget):
    """Barra de progresso e lista das etapas do diagnóstico."""

    def __init__(self, steps):
        super().__init__()
        self.setStyleSheet(LOADING_STYLE)
        self.steps = steps
        outer = QHBoxLayout(self)
        column = QWidget()
        column.setFixedWidth(440)
        outer.addWidget(column, 0, Qt.AlignmentFlag.AlignCenter)
        layout = QVBoxLayout(column)
        layout.setSpacing(6)
        layout.addWidget(logo(96), 0, Qt.AlignmentFlag.AlignHCenter)
        layout.addSpacing(10)
        self.title = _label("", "title")
        layout.addWidget(self.title)
        layout.addWidget(_label("Somente leitura: nada está sendo alterado.", wrap=True))
        layout.addSpacing(10)
        self.bar = QProgressBar()
        self.bar.setRange(0, len(steps) * 100)
        self.bar.setTextVisible(False)
        layout.addWidget(self.bar)
        self.current = _label("", "current", wrap=True)
        layout.addWidget(self.current)
        layout.addSpacing(10)
        self.rows = [_label("") for _ in steps]
        for row in self.rows:
            layout.addWidget(row)
        self.animation = QPropertyAnimation(self.bar, b"value", self)
        self.animation.setDuration(250)
        self.animation.setEasingCurve(QEasingCurve.Type.OutCubic)

    def start(self):
        self.animation.stop()
        self.bar.setValue(0)
        self.title.setText("Analisando este computador")
        self.current.setText("Iniciando…")
        for row, name in zip(self.rows, self.steps):
            row.setText(f"○  {name}")
            row.setEnabled(False)

    def advance(self, step):
        """Marcar as etapas anteriores como concluídas e `step` como em andamento."""
        for index, (row, name) in enumerate(zip(self.rows, self.steps)):
            row.setText(f"{'✓' if index < step else '●' if index == step else '○'}  {name}")
            row.setEnabled(index <= step)
        self.current.setText(f"Etapa {step + 1} de {len(self.steps)}: {self.steps[step]}…")
        self.animation.stop()
        # Etapas concluídas aparecem de imediato; só o avanço da etapa atual é animado.
        self.bar.setValue(max(self.bar.value(), step * 100))
        self.animation.setStartValue(self.bar.value())
        self.animation.setEndValue(step * 100 + 50)
        self.animation.start()


    def finish(self):
        """Completar a barra e anunciar o resultado antes de sair da tela."""
        for row, name in zip(self.rows, self.steps):
            row.setText(f"✓  {name}")
            row.setEnabled(True)
        self.title.setText("Diagnóstico pronto")
        self.current.setText("Tudo lido. Abrindo o configurador…")
        self.animation.stop()
        self.animation.setStartValue(self.bar.value())
        self.animation.setEndValue(self.bar.maximum())
        self.animation.start()


FULL = 1000  # passos da barra de espera


class Busy(QWidget):
    """Cobre a área de páginas enquanto uma tarefa roda, em vez de deixar a tela esmaecida."""

    def __init__(self, parent, area):
        super().__init__(parent)
        self.area = area
        self.setStyleSheet(LOADING_STYLE)
        self.setAutoFillBackground(True)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(40, 40, 40, 40)
        layout.addStretch(1)
        layout.addWidget(logo(96), 0, Qt.AlignmentFlag.AlignHCenter)
        layout.addSpacing(10)
        self.message = _label("", "title", wrap=True)
        self.message.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.message)
        self.bar = QProgressBar()
        self.bar.setRange(0, FULL)
        self.bar.setTextVisible(False)
        self.bar.setFixedWidth(360)
        layout.addWidget(self.bar, 0, Qt.AlignmentFlag.AlignHCenter)
        layout.addStretch(1)
        self.animation = QPropertyAnimation(self.bar, b"value", self)
        self.animation.finished.connect(self._filled)
        self.ending = False
        area.installEventFilter(self)
        self.hide()

    def eventFilter(self, watched, event):
        if event.type() in (QEvent.Type.Resize, QEvent.Type.Move):
            self.setGeometry(self.area.geometry())
        return False

    def begin(self, text):
        self.message.setText(text)
        self.ending = False
        self.bar.setValue(0)
        # A duração não é conhecida: a barra avança cada vez mais devagar e só completa no fim.
        self._fill(FULL * 92 // 100, 20000, QEasingCurve.Type.OutQuart)
        self.setGeometry(self.area.geometry())
        self.show()
        self.raise_()

    def _fill(self, value, duration, curve):
        self.animation.stop()
        self.animation.setStartValue(self.bar.value())
        self.animation.setEndValue(value)
        self.animation.setDuration(duration)
        self.animation.setEasingCurve(curve)
        self.animation.start()

    def end(self):
        """Completar a barra e só então revelar a tela."""
        if self.isHidden():
            return
        self.ending = True
        self._fill(FULL, 350, QEasingCurve.Type.InOutCubic)

    def _filled(self):
        if not self.ending:
            return
        self.ending = False
        snapshot = self.grab()
        self.hide()
        fade_over(self.area, snapshot, 250)


def fade_over(container, snapshot, duration=400):
    """Dissolver a imagem da tela anterior sobre a atual."""
    veil = QLabel(container)
    veil.setPixmap(snapshot)
    veil.setGeometry(container.rect())
    veil.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
    effect = QGraphicsOpacityEffect(veil)
    veil.setGraphicsEffect(effect)
    animation = QPropertyAnimation(effect, b"opacity", veil)
    animation.setDuration(duration)
    animation.setStartValue(1.0)
    animation.setEndValue(0.0)
    animation.setEasingCurve(QEasingCurve.Type.InOutCubic)
    animation.finished.connect(veil.deleteLater)
    veil.show()
    veil.raise_()
    animation.start()


NOTICE_MS = 12_000


class Banner(QFrame):
    """Aviso temporário de sucesso ou de falha, com botão para fechar antes do tempo."""

    def __init__(self):
        super().__init__()
        self.setObjectName("banner")
        row = QHBoxLayout(self)
        row.setContentsMargins(12, 6, 6, 6)
        self.message = QLabel()
        self.message.setWordWrap(True)
        self.message.setTextFormat(Qt.TextFormat.PlainText)
        self.message.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        row.addWidget(self.message, 1)
        self.close_button = QPushButton("✕")
        self.close_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.close_button.setToolTip("Fechar aviso")
        self.close_button.setAccessibleName("Fechar aviso")
        self.close_button.setFixedSize(28, 28)
        self.close_button.clicked.connect(self.hide)
        row.addWidget(self.close_button, 0, Qt.AlignmentFlag.AlignTop)
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.setInterval(NOTICE_MS)
        self.timer.timeout.connect(self.hide)
        self.hide()

    def announce(self, text, ok=True):
        color = "#1e6b3a" if ok else "#8a2630"
        self.setStyleSheet(
            f"#banner {{ background: {color}; border-radius: 6px; }}"
            "#banner QLabel { background: transparent; color: white; font-weight: bold; }"
            "#banner QPushButton { background: transparent; color: white; border: none; border-radius: 4px;"
            " font-weight: bold; }"
            "#banner QPushButton:hover, #banner QPushButton:focus { background: rgba(255, 255, 255, 60); }")
        self.message.setText(f"{'✓' if ok else '✕'}  {text}")
        self.show()
        self.timer.start()  # um aviso novo reinicia a contagem

    def text(self):
        return self.message.text()

    def hideEvent(self, event):
        # Só o fechamento encerra a contagem; trocar de tela não.
        if self.isHidden():
            self.timer.stop()
        super().hideEvent(event)


def build_home(window, report):
    """Montar a tela inicial e guardar em `window` os botões usados pelo restante da interface."""
    page = QWidget()
    page.setStyleSheet(STYLE)
    root = QHBoxLayout(page)
    root.setContentsMargins(0, 0, 0, 0)
    root.setSpacing(0)

    sidebar = window.sidebar = Sidebar()
    root.addWidget(sidebar)
    pixmap = QStyle.StandardPixmap
    section, entry = sidebar.section, sidebar.entry

    section("SALVAR")
    window.select = entry("Salvar novo preset →", "document-save", pixmap.SP_DialogSaveButton,
                          window.start_new_capture, "Escolher o que entra em um preset novo", "primary")
    section("APLICAR")
    entry("Galeria de presets", "view-preview", pixmap.SP_DesktopIcon, window.open_gallery,
          "Ver a aparência e o conteúdo dos presets disponíveis")
    entry("Importar para aplicar…", "document-open", pixmap.SP_DialogOpenButton, window.open_preset,
          "Abrir um preset, conferir a prévia e aplicar")
    entry("Recuperar backup…", "edit-undo", pixmap.SP_ArrowBack, window.open_backups,
          "Desfazer uma aplicação anterior")
    section("MAIS")
    advanced = sidebar.advanced()
    window.reference_btn = advanced("Comparar com referência…", "kompare", pixmap.SP_FileDialogContentsView,
                                 window.open_reference, "Marcar o que difere de um preset usado como base")
    window.history_btn = advanced("Histórico Git…", "view-history", pixmap.SP_BrowserReload, window.open_history,
                               "Ver e registrar versões de um preset")
    sidebar.menu.addStretch(1)
    window.refresh = entry("Atualizar diagnóstico", "view-refresh", pixmap.SP_BrowserReload, window.scan,
                           "Ler o sistema novamente")
    window.uninstall_btn = entry("Desinstalar…", "edit-delete", pixmap.SP_TrashIcon, window.open_uninstall,
                                 "Remover o Configurador deste computador")

    content = QVBoxLayout()
    content.setContentsMargins(20, 18, 20, 14)
    content.setSpacing(12)
    root.addLayout(content, 1)

    window.home_banner = Banner()
    content.addWidget(window.home_banner)
    content.addWidget(_label("Visão geral", "title"))
    content.addWidget(_label("Salve as configurações deste computador em um preset ou aplique um preset existente. "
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
    content.addLayout(grid)

    # O diagnóstico ocupa toda a altura que sobra abaixo do resumo.
    content.addWidget(_label("Diagnóstico do ambiente", "section"))
    content.addWidget(report, 1)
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
