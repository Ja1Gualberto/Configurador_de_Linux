"""Valores estruturados (JSON canônico) com validação estrita, sem acesso ao sistema."""

from hashlib import sha256
import json

from .security import SECRET, Invalid, text

MAX_VALUE = 64 * 1024
WIDGET = r"org\.kde\.[A-Za-z0-9_]+(?:\.[A-Za-z0-9_]+){0,6}"
CONNECTOR = r"[A-Za-z][A-Za-z0-9-]{0,31}"
MODE = r"[0-9]{3,5}x[0-9]{3,5}@[0-9]{2,3}"
DEVICE = r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,191}"
RULE_ID = r"[A-Za-z0-9][A-Za-z0-9-]{0,47}"
LAUNCHER = r"(?:applications:[A-Za-z0-9][A-Za-z0-9._-]{0,127}\.desktop|preferred://[a-z]{3,20})"

# Somente estas chaves de widgets são transportadas: widget -> {chave: (grupo, padrão)}
WIDGET_SETTINGS = {
    "org.kde.plasma.icontasks": {"launchers": ("General", None)},
    "org.kde.plasma.taskmanager": {"launchers": ("General", None)},
    "org.kde.plasma.digitalclock": {
        "showDate": ("Appearance", r"true|false"),
        "showSeconds": ("Appearance", r"[0-2]|true|false"),
        "use24hFormat": ("Appearance", r"[0-2]"),
    },
}

_RULE_PROPERTIES = (
    "position", "size", "desktops", "maximizehoriz", "maximizevert", "minimize", "fullscreen",
    "above", "below", "noborder", "skiptaskbar", "skippager", "skipswitcher",
    "opacityactive", "opacityinactive",
)
RULE_KEYS = frozenset(
    ("Description", "wmclass", "wmclassmatch", "wmclasscomplete", "types", "title", "titlematch",
     "windowrole", "windowrolematch")
    + _RULE_PROPERTIES + tuple(name + "rule" for name in _RULE_PROPERTIES)
)


def _require(condition):
    if not condition:
        raise Invalid("Valor estruturado inválido ou fora da cobertura.")


def _fields(value, names):
    _require(isinstance(value, dict) and set(value) == set(names))


def _integer(value, low, high):
    _require(type(value) is int and low <= value <= high)


def _free(value, limit=160):
    _require(isinstance(value, str) and len(value) <= limit and value.isprintable() and not SECRET.search(value))


def _settings(widget, settings):
    allowed = WIDGET_SETTINGS.get(widget, {})
    _require(isinstance(settings, dict) and set(settings) <= set(allowed))
    for key, value in settings.items():
        if key == "launchers":
            _require(isinstance(value, str) and len(value) <= 4096)
            for item in value.split(",") if value else ():
                text(item, LAUNCHER)
        else:
            text(value, allowed[key][1])


def _panels(value):
    _require(isinstance(value, list) and len(value) <= 8)
    for panel in value:
        _fields(panel, ("screen", "location", "height", "alignment", "lengthMode", "floating", "hiding", "widgets"))
        _integer(panel["screen"], 0, 7)
        _integer(panel["height"], 16, 256)
        _require(panel["location"] in ("top", "bottom", "left", "right"))
        _require(panel["alignment"] in ("left", "center", "right"))
        _require(panel["lengthMode"] in ("fill", "fit", "custom"))
        _require(panel["hiding"] in ("none", "autohide", "dodgewindows", "windowsgobelow", "windowscover"))
        _require(type(panel["floating"]) is bool)
        _require(isinstance(panel["widgets"], list) and len(panel["widgets"]) <= 48)
        for widget in panel["widgets"]:
            _fields(widget, ("type", "settings"))
            text(widget["type"], WIDGET)
            _settings(widget["type"], widget["settings"])


def _desktop_widgets(value):
    _require(isinstance(value, list) and len(value) <= 48)
    for widget in value:
        _fields(widget, ("type", "x", "y", "width", "height"))
        text(widget["type"], WIDGET)
        for key in ("x", "y"):
            _integer(widget[key], 0, 16384)
        for key in ("width", "height"):
            _integer(widget[key], 1, 8192)


def _rules(value):
    _require(isinstance(value, list) and len(value) <= 64)
    seen = set()
    for rule in value:
        _fields(rule, ("id", "settings"))
        text(rule["id"], RULE_ID)
        _require(rule["id"] not in seen)
        seen.add(rule["id"])
        _require(isinstance(rule["settings"], dict) and rule["settings"] and set(rule["settings"]) <= RULE_KEYS)
        for item in rule["settings"].values():
            _free(item)


def _layout(value):
    _require(isinstance(value, list) and 1 <= len(value) <= 8)
    names = set()
    for output in value:
        _fields(output, ("name", "enabled", "mode", "x", "y", "scale", "rotation", "priority"))
        text(output["name"], CONNECTOR)
        _require(output["name"] not in names and type(output["enabled"]) is bool)
        names.add(output["name"])
        text(output["mode"], MODE)
        _integer(output["x"], -32768, 32768)
        _integer(output["y"], -32768, 32768)
        _require(type(output["scale"]) in (int, float) and 0.5 <= output["scale"] <= 4)
        _require(output["rotation"] in ("none", "left", "inverted", "right"))
        _integer(output["priority"], 0, 8)
    _require(any(output["enabled"] for output in value))


def _audio(value):
    _fields(value, ("device", "volume", "muted"))
    text(value["device"], DEVICE)
    # Acima de 100% pode danificar caixas e audição: não é transportado.
    _integer(value["volume"], 0, 100)
    _require(type(value["muted"]) is bool)


VALIDATORS = {"panels": _panels, "desktop_widgets": _desktop_widgets, "rules": _rules,
              "layout": _layout, "audio": _audio}


def encode(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def canonical(kind, value):
    """Validar e devolver a representação única usada para comparar e versionar."""
    _require(isinstance(value, str) and len(value) <= MAX_VALUE)
    try:
        data = json.loads(value)
    except (ValueError, RecursionError):
        raise Invalid("Valor estruturado ilegível.") from None
    VALIDATORS[kind](data)
    return encode(data)


def summarize(kind, value):
    """Descrição curta para telas; o dígito final distingue conteúdos diferentes."""
    try:
        data = json.loads(value)
        if kind == "panels":
            detail = f"{len(data)} painel(is), {sum(len(p['widgets']) for p in data)} widget(s)"
        elif kind == "desktop_widgets":
            detail = f"{len(data)} widget(s) na área de trabalho"
        elif kind == "rules":
            detail = f"{len(data)} regra(s): " + ", ".join(r["settings"].get("Description", r["id"]) for r in data)
        elif kind == "layout":
            detail = "; ".join(f"{o['name']} {o['mode']} em {o['x']},{o['y']}" if o["enabled"]
                               else f"{o['name']} desligada" for o in data)
        else:
            detail = f"{data['device']} {data['volume']}%" + (" (mudo)" if data["muted"] else "")
    except (ValueError, KeyError, TypeError, AttributeError):
        return value
    return f"{detail} [{sha256(value.encode()).hexdigest()[:6]}]"
