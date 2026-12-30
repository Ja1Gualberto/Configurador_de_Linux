"""Galeria dos presets disponíveis: prévia ilustrativa, resumo do conteúdo e inclusão de novos."""

import base64
from dataclasses import dataclass
import json
import os
from pathlib import Path

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QImage, QLinearGradient, QPainter, QPainterPath, QPixmap
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QScrollArea, QStyle, QVBoxLayout, QWidget

from . import profiles, storage
from .home import Banner
from .images import decode
from .module_specs import ALL_LABELS, MODULE_SPECS
from .security import Invalid

WIDTH, HEIGHT = 400, 225
MAX_PRESETS = 40
CARD_STYLE = """
#presetCard { background: palette(base); border: 1px solid palette(mid); border-radius: 10px; }
#presetName { font-size: 17px; font-weight: bold; }
QPushButton#primary { background: palette(highlight); color: palette(highlighted-text); font-weight: bold;
    border: none; border-radius: 6px; padding: 8px 16px; }
"""


def default_folder():
    """A pasta presets/ do checkout ou, no pacote instalado, a distribuída com ele."""
    checkout = Path(__file__).resolve().parents[2] / "presets"
    return checkout if checkout.is_dir() else Path("/usr/share/configurador-linux/presets")


@dataclass
class Entry:
    path: Path
    resolved: object = None
    preview: QImage | None = None
    lines: tuple = ()
    error: str = ""


def _structured(values, key, empty):
    try:
        return json.loads(values[key])
    except (KeyError, ValueError):
        return empty


def describe(preset):
    """Explicar em linhas curtas o que o preset contém."""
    values = profiles.flatten_modules(preset)
    lines = []
    if "wallpaper" in values:
        lines.append("Papel de parede, o mesmo em todas as telas")
    look = [f"{name} {values[key].split(',')[0]}" for key, name in
            (("colors", "cores"), ("icons", "ícones"), ("font", "fonte")) if key in values]
    if look:
        lines.append("Aparência: " + ", ".join(look))
    panels = _structured(values, "shell:panels", [])
    if panels:
        lines.append(f"{len(panels)} painel(is) com {sum(len(p['widgets']) for p in panels)} widget(s)")
    widgets = _structured(values, "shell:desktop_widgets", [])
    if widgets:
        lines.append(f"{len(widgets)} widget(s) na área de trabalho")
    outputs = _structured(values, "display:layout", [])
    if outputs:
        lines.append(f"Disposição de {len(outputs)} monitor(es)")
    shown = {"colors", "icons", "font", "wallpaper", "shell:panels", "shell:desktop_widgets", "display:layout"}
    groups = {}
    for key in values:
        if key not in shown:
            groups.setdefault(key.split(":", 1)[0] if ":" in key else "kde", []).append(ALL_LABELS.get(key, key))
    for module, labels in groups.items():
        title = MODULE_SPECS[module].title
        lines.append(f"{title}: {labels[0]}" if len(labels) == 1 else f"{title}: {len(labels)} ajustes")
    if preset["programs"]:
        names = ", ".join(item["name"] for item in preset["programs"][:4])
        more = "…" if len(preset["programs"]) > 4 else ""
        lines.append(f"{len(preset['programs'])} programa(s): {names}{more}")
    environment = preset["environment"]
    lines.append(f"Criado em {environment['distribution']} com Plasma {environment['plasma']}")
    return tuple(lines)


def render(preset):
    """Desenho esquemático da área de trabalho; não é uma captura de tela."""
    values = profiles.flatten_modules(preset)
    image = QImage(WIDTH, HEIGHT, QImage.Format.Format_ARGB32_Premultiplied)
    image.fill(Qt.GlobalColor.transparent)
    painter = QPainter(image)
    painter.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
    clip = QPainterPath()
    clip.addRoundedRect(QRectF(0, 0, WIDTH, HEIGHT), 8, 8)
    painter.setClipPath(clip)

    asset = preset["resources"].get(values.get("wallpaper", ""))
    if asset:
        wall = decode(base64.b64decode(asset["base64"])).scaled(
            WIDTH, HEIGHT, Qt.AspectRatioMode.KeepAspectRatioByExpanding, Qt.TransformationMode.SmoothTransformation)
        painter.drawImage((WIDTH - wall.width()) // 2, (HEIGHT - wall.height()) // 2, wall)
    else:
        gradient = QLinearGradient(0, 0, WIDTH, HEIGHT)
        gradient.setColorAt(0, QColor("#3b4252"))
        gradient.setColorAt(1, QColor("#1f232b"))
        painter.fillRect(0, 0, WIDTH, HEIGHT, gradient)

    light = "light" in values.get("colors", "").lower()
    surface = QColor(235, 237, 240, 230) if light else QColor(30, 32, 36, 230)
    mark = QColor(60, 60, 70) if light else QColor(220, 224, 230)
    outputs = [o for o in _structured(values, "display:layout", []) if o["enabled"]]
    primary = min(outputs, key=lambda o: o["priority"] or 99, default=None)
    screen_w, screen_h = (int(n) for n in primary["mode"].split("@")[0].split("x")) if primary else (1920, 1080)
    scale_x, scale_y = WIDTH / screen_w, HEIGHT / screen_h
    painter.setPen(Qt.PenStyle.NoPen)

    for widget in _structured(values, "shell:desktop_widgets", []):
        painter.setBrush(surface)
        painter.drawRoundedRect(QRectF(widget["x"] * scale_x, widget["y"] * scale_y,
                                       widget["width"] * scale_x, widget["height"] * scale_y), 6, 6)

    for panel in _structured(values, "shell:panels", []):
        if panel["screen"] != 0:
            continue
        vertical = panel["location"] in ("left", "right")
        total = HEIGHT if vertical else WIDTH
        thick = max(9.0, panel["height"] * scale_y)
        gap = 3 if panel["floating"] else 0
        length = total * {"fill": 1.0, "custom": 0.7, "fit": 0.45}[panel["lengthMode"]] - 2 * gap
        start = {"left": gap, "center": (total - length) / 2, "right": total - length - gap}[panel["alignment"]]
        edge = gap if panel["location"] in ("top", "left") else (WIDTH if vertical else HEIGHT) - thick - gap
        rect = QRectF(edge, start, thick, length) if vertical else QRectF(start, edge, length, thick)
        painter.setBrush(surface)
        painter.drawRoundedRect(rect, 4 if gap else 0, 4 if gap else 0)
        # Cada widget vira uma marca; o gerenciador de tarefas ocupa mais espaço.
        painter.setBrush(mark)
        size, offset = thick * 0.5, thick * 0.25
        position = offset
        for widget in panel["widgets"]:
            long = size * (4 if "task" in widget["type"] else 1)
            if position + long > length - offset:
                break
            box = (QRectF(edge + offset, start + position, size, long) if vertical
                   else QRectF(start + position, edge + offset, long, size))
            painter.drawRoundedRect(box, 2, 2)
            position += long + offset
    painter.end()
    return image


def load(folder):
    """Ler e validar os presets da pasta; arquivos inválidos aparecem com o motivo."""
    entries = []
    for path in sorted(Path(folder).glob("*.json"))[:MAX_PRESETS]:
        entry = Entry(path.absolute())
        try:
            entry.resolved = storage.load_resolved(entry.path)
            preset = entry.resolved.effective
            entry.lines, entry.preview = describe(preset), render(preset)
        except (Invalid, OSError, ValueError, KeyError, TypeError) as error:
            entry.resolved = None
            entry.error = str(error) if isinstance(error, Invalid) else "Não foi possível ler este arquivo."
        entries.append(entry)
    return entries


def add(source, folder, bundled):
    """Copiar um preset validado para a pasta do usuário, sem substituir nenhum; devolve o destino."""
    source = Path(source)
    preset = storage.load(source)
    resolved = storage.load_resolved(source)
    if preset.get("base"):
        preset = resolved.effective  # a base não vai junto: guardar já composto
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    path, number = folder / f"{source.stem}.json", 0
    while os.path.lexists(path) or os.path.lexists(bundled / path.name):
        number += 1
        path = folder / f"{source.stem}{number}.json"
    storage.export(path, preset)
    return path


class Gallery(QWidget):
    def __init__(self, header, use, update, update_file):
        """`header` é o cabeçalho da página; `use` recebe o preset escolhido e `update`, o caminho
        do preset a atualizar. `update_file` pede um arquivo de fora da galeria."""
        super().__init__()
        self.use, self.update_preset = use, update
        self.setStyleSheet(CARD_STYLE)
        layout = QVBoxLayout(self)
        layout.addWidget(header)
        self.banner = Banner()
        layout.addWidget(self.banner)
        self.folder_label = QLabel()
        self.folder_label.setWordWrap(True)
        row = QHBoxLayout()
        layout.addLayout(row)
        row.addWidget(self.folder_label, 1)
        self.update_file_btn = QPushButton("Atualizar arquivo…")
        self.update_file_btn.setToolTip("Escolher um preset .json salvo fora da galeria e atualizá-lo")
        self.update_file_btn.clicked.connect(lambda _=False: update_file())
        self.update_file_btn.setIcon(self._pencil())
        row.addWidget(self.update_file_btn)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        layout.addWidget(self.scroll, 1)
        self.cards = []

    def _pencil(self):
        return QIcon.fromTheme("document-edit", self.style().standardIcon(QStyle.StandardPixmap.SP_FileIcon))

    def show_entries(self, added, entries):
        note = f"Os presets que você adicionar ficam em {added}"
        self.folder_label.setText(note if entries else f"Nenhum preset ainda. {note}")
        holder = QWidget()
        column = QVBoxLayout(holder)
        column.setSpacing(12)
        self.cards = [self._card(entry) for entry in entries]
        for card in self.cards:
            column.addWidget(card)
        column.addStretch(1)
        self.scroll.setWidget(holder)

    def _card(self, entry):
        card = QFrame()
        card.setObjectName("presetCard")
        row = QHBoxLayout(card)
        row.setContentsMargins(14, 14, 14, 14)
        row.setSpacing(16)
        if entry.preview is not None:
            picture = QLabel()
            picture.setPixmap(QPixmap.fromImage(entry.preview))
            picture.setToolTip("Prévia ilustrativa: não é uma captura de tela.")
            row.addWidget(picture, 0, Qt.AlignmentFlag.AlignTop)
        details = QVBoxLayout()
        row.addLayout(details, 1)
        title = entry.path.stem.replace("-", " ").replace("_", " ")
        name = QLabel(title[:1].upper() + title[1:])
        name.setObjectName("presetName")
        name.setTextFormat(Qt.TextFormat.PlainText)
        details.addWidget(name)
        text = QLabel(entry.error or "\n".join(f"• {line}" for line in entry.lines))
        text.setTextFormat(Qt.TextFormat.PlainText)
        text.setWordWrap(True)
        details.addWidget(text)
        details.addStretch(1)
        if entry.resolved is not None:
            button = QPushButton("Usar este preset →")
            button.setObjectName("primary")
            button.setToolTip("Abre a prévia; nada é aplicado sem a sua autorização.")
            button.clicked.connect(lambda _=False, chosen=entry.resolved: self.use(chosen))
            actions = QHBoxLayout()
            details.addLayout(actions)
            actions.addWidget(button)
            update = QPushButton("Atualizar")
            update.setObjectName("update")
            update.setIcon(self._pencil())
            update.setToolTip("Refaz este preset com o estado atual; você revisa antes de salvar.")
            update.clicked.connect(lambda _=False, path=entry.path: self.update_preset(path))
            actions.addWidget(update)
            actions.addStretch(1)
        return card
