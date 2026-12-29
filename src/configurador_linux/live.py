"""Áreas aplicadas por serviços da sessão: Plasma, KWin, KScreen, áudio, bloqueio e login.

Cada adaptador oferece: capture(), read(desejado), snapshot(), apply(desejado) e restore(estado).
`read` devolve (valor atual canônico, problema); os estados são dados JSON guardados no backup.
"""

import base64
import configparser
import io
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory
import time
from urllib.parse import unquote, urlsplit
from uuid import uuid4

from . import local_state, programs, structured
from .images import clean_image, image_extension
from .security import MAX_IMAGE, Invalid, read_regular, text

PLASMA = ("busctl", "--user", "--json=short", "call", "org.kde.plasmashell", "/PlasmaShell",
          "org.kde.PlasmaShell", "evaluateScript", "s")
SYSTEM_PLASMOIDS = Path("/usr/share/plasma/plasmoids")
LOGIN_CONFIG = Path("/etc/plasmalogin.conf")
IMAGE_GROUP = "Greeter][Wallpaper][org.kde.image][General"
ROTATIONS = {1: "none", 2: "left", 4: "inverted", 8: "right"}

DUMP_PANELS = """
print(JSON.stringify(panels().map(function(p) {
  return {screen: p.screen, location: p.location, height: p.height, alignment: p.alignment,
    lengthMode: p.lengthMode, floating: p.floating == true, hiding: p.hiding,
    widgets: p.widgets().slice().sort(function(a, b) { return a.index - b.index; }).map(function(w) {
      var settings = {};
      var wanted = WANTED[w.type] || {};
      for (var key in wanted) {
        w.currentConfigGroup = [wanted[key]];
        var value = w.readConfig(key, "");
        if (String(value) !== "") settings[key] = String(value);
      }
      return {type: w.type, settings: settings};
    })};
})));
"""
BUILD_PANELS = """
var missing = [];
DATA.forEach(function(p) { p.widgets.forEach(function(w) {
  if (knownWidgetTypes.indexOf(w.type) < 0) missing.push(w.type); }); });
if (missing.length === 0) {
  var old = panels();
  DATA.forEach(function(data) {
    var panel = new Panel;
    panel.screen = Math.min(data.screen, screenCount - 1);
    panel.location = data.location;
    panel.height = data.height;
    panel.alignment = data.alignment;
    panel.lengthMode = data.lengthMode;
    panel.floating = data.floating;
    panel.hiding = data.hiding;
    data.widgets.forEach(function(item) {
      var widget = panel.addWidget(item.type);
      for (var key in item.settings) {
        widget.currentConfigGroup = [WANTED[item.type][key]];
        widget.writeConfig(key, item.settings[key]);
      }
      widget.reloadConfig();
    });
  });
  old.forEach(function(panel) { panel.remove(); });
}
print(JSON.stringify(missing));
"""
# widget.geometry soma a área reservada por painéis (até de painéis já removidos);
# a posição gravada na configuração é a que addWidget recebe de volta.
DUMP_DESKTOP = """
var list = [];
desktops().forEach(function(d) {
  if (d.screen !== 0) return;
  var screen = screenGeometry(0);
  d.currentConfigGroup = [];
  var saved = String(d.readConfig("ItemGeometries-" + screen.width + "x" + screen.height, ""));
  var stored = {};
  saved.split(";").forEach(function(entry) {
    var match = /^Applet-([0-9]+):(-?[0-9.]+),(-?[0-9.]+),([0-9.]+),([0-9.]+),/.exec(entry);
    if (match) stored[match[1]] = {x: +match[2], y: +match[3], width: +match[4], height: +match[5]};
  });
  list = d.widgets().map(function(w) {
    var g = stored[w.id] || w.geometry;
    return {type: w.type, x: Math.max(0, Math.round(g.x)), y: Math.max(0, Math.round(g.y)),
            width: Math.max(1, Math.round(g.width)), height: Math.max(1, Math.round(g.height))};
  });
});
print(JSON.stringify(list));
"""
BUILD_DESKTOP = """
var missing = DATA.filter(function(w) { return knownWidgetTypes.indexOf(w.type) < 0; })
                  .map(function(w) { return w.type; });
if (missing.length === 0) {
  desktops().forEach(function(d) {
    if (d.screen !== 0) return;
    d.widgets().forEach(function(w) { w.remove(); });
    DATA.forEach(function(w) { d.addWidget(w.type, w.x, w.y, w.width, w.height); });
  });
}
print(JSON.stringify(missing));
"""


class Adapter:
    kind = ""

    def __init__(self, context, item_id):
        self.context = context
        self.item_id = item_id

    def run(self, *args):
        return self.context.run(*args)

    def capture(self):
        raise NotImplementedError

    def adapt(self, desired):
        """Ajustar o valor do preset ao que este destino comporta; devolve (valor, aviso)."""
        return desired, ""

    def read(self, desired):
        return self.capture(), ""

    def snapshot(self):
        return self.capture()

    def apply(self, desired, images):
        raise NotImplementedError

    def restore(self, state):
        self.apply(state, {})


class Shell(Adapter):
    def evaluate(self, script, data=None):
        wanted = {widget: {key: spec[0] for key, spec in keys.items()}
                  for widget, keys in structured.WIDGET_SETTINGS.items()}
        head = f"var WANTED = {json.dumps(wanted)};\n"
        if data is not None:
            # json.dumps com ensure_ascii produz somente literais JavaScript inertes.
            head += f"var DATA = {json.dumps(data)};\n"
        try:
            return json.loads(json.loads(self.run(*PLASMA, head + script))["data"][0])
        except (ValueError, KeyError, IndexError, TypeError):
            raise Invalid("O Plasma não respondeu de forma verificável.") from None

    def check_local_override(self, widgets):
        for widget in widgets:
            if (self.context.user_plasmoids / widget).exists():
                raise Invalid(f"Widget {widget} foi substituído por uma cópia local não verificada.")


class Panels(Shell):
    def capture(self):
        panels = self.evaluate(DUMP_PANELS)
        for panel in panels:
            kept = []
            for widget in panel["widgets"]:
                if not re.fullmatch(structured.WIDGET, widget["type"]):
                    self.context.warn(f"Widget de terceiros ignorado: {widget['type'][:80]}")
                    continue
                settings = widget["settings"]
                if "launchers" in settings:
                    good = [item for item in settings["launchers"].split(",")
                            if re.fullmatch(structured.LAUNCHER, item)]
                    if settings["launchers"] and len(good) != len(settings["launchers"].split(",")):
                        self.context.warn("Atalhos fixados que apontam para arquivos foram ignorados.")
                    settings["launchers"] = ",".join(good)
                kept.append(widget)
            panel["widgets"] = kept
        return structured.canonical("panels", structured.encode(panels))

    def adapt(self, desired):
        panels = json.loads(desired)
        screens = self.evaluate("print(JSON.stringify(screenCount));")
        kept = [panel for panel in panels if panel["screen"] < screens]
        if len(kept) == len(panels):
            return desired, ""
        if not kept:
            return structured.canonical("panels", structured.encode([{**p, "screen": 0} for p in panels])), \
                "Os painéis eram de telas que não existem aqui; serão colocados na primeira."
        return structured.canonical("panels", structured.encode(kept)), \
            f"{len(panels) - len(kept)} painel(is) de telas que não existem aqui ficam de fora."

    def apply(self, desired, images):
        data = json.loads(structured.canonical("panels", desired))
        self.check_local_override({w["type"] for p in data for w in p["widgets"]})
        missing = self.evaluate(BUILD_PANELS, data)
        if missing:
            raise Invalid("Widgets ausentes no destino: " + ", ".join(missing))


class DesktopWidgets(Shell):
    def capture(self):
        widgets = []
        for widget in self.evaluate(DUMP_DESKTOP):
            if re.fullmatch(structured.WIDGET, widget["type"]):
                widgets.append(widget)
            else:
                self.context.warn(f"Widget de terceiros ignorado: {widget['type'][:80]}")
        return structured.canonical("desktop_widgets", structured.encode(widgets))

    def apply(self, desired, images):
        data = json.loads(structured.canonical("desktop_widgets", desired))
        self.check_local_override({w["type"] for w in data})
        missing = self.evaluate(BUILD_DESKTOP, data)
        if missing:
            raise Invalid("Widgets ausentes no destino: " + ", ".join(missing))
        # O Plasma reposiciona os widgets depois de criá-los; conferir só após acomodar.
        time.sleep(self.context.settle * 3)


def _ini(data):
    parser = configparser.RawConfigParser(strict=False, delimiters=("=",), default_section="\0")
    parser.optionxform = str
    if data:
        parser.read_string(data.decode("utf-8"))
    return parser


def _dump_ini(parser):
    buffer = io.StringIO()
    parser.write(buffer, space_around_delimiters=False)
    return buffer.getvalue().encode("utf-8")


class WindowRules(Adapter):
    """Acrescenta ou substitui regras por identificador, preservando as demais do destino."""

    def path(self):
        return self.context.config / "kwinrulesrc"

    def _load(self):
        file = local_state.read_optional(self.path())
        parser = _ini(file.data if file else b"")
        general = dict(parser.items("General")) if parser.has_section("General") else {}
        # O KWin recente regrava a lista como Order; versões anteriores usam rules.
        listed = general.get("Order") or general.get("rules", "")
        return file, parser, [item for item in listed.split(",") if item and parser.has_section(item)]

    def _rules(self, wanted=None):
        _, parser, ids = self._load()
        rules = []
        for rule_id in ids:
            if wanted is not None and rule_id not in wanted:
                continue
            settings = {k: v for k, v in parser.items(rule_id) if k in structured.RULE_KEYS}
            candidate = {"id": rule_id, "settings": settings}
            try:
                structured.canonical("rules", structured.encode([candidate]))
            except Invalid:
                self.context.warn("Uma regra de janela suspeita ou não suportada foi ignorada.")
                continue
            rules.append(candidate)
        return structured.canonical("rules", structured.encode(rules))

    def capture(self):
        return self._rules()

    def read(self, desired):
        order = [rule["id"] for rule in json.loads(desired)]
        current = {rule["id"]: rule for rule in json.loads(self._rules(set(order)))}
        return structured.encode([current[i] for i in order if i in current]), ""

    def snapshot(self):
        file = local_state.read_optional(self.path())
        return None if file is None else base64.b64encode(file.data).decode()

    def _publish(self, data):
        before = local_state.read_optional(self.path())
        if data is None:
            local_state.replace(self.path(), before, None)
        else:
            after = local_state.File(data, before.mode if before else 0o600)
            if after != before:
                local_state.ensure_parent(self.path())
                local_state.replace(self.path(), before, after)
        self.run("busctl", "--user", "call", "org.kde.KWin", "/KWin", "org.kde.KWin", "reconfigure")

    def apply(self, desired, images):
        _, parser, ids = self._load()
        for rule in json.loads(structured.canonical("rules", desired)):
            if parser.has_section(rule["id"]):
                parser.remove_section(rule["id"])
            parser.add_section(rule["id"])
            for key, value in sorted(rule["settings"].items()):
                parser.set(rule["id"], key, value)
            if rule["id"] not in ids:
                ids.append(rule["id"])
        if not parser.has_section("General"):
            parser.add_section("General")
        parser.set("General", "count", str(len(ids)))
        parser.set("General", "rules", ",".join(ids))
        parser.set("General", "Order", ",".join(ids))
        self._publish(_dump_ini(parser))

    def restore(self, state):
        self._publish(None if state is None else base64.b64decode(state, validate=True))


class Layout(Adapter):
    def _outputs(self):
        try:
            return [o for o in json.loads(self.run("kscreen-doctor", "-j"))["outputs"] if o.get("connected", True)]
        except (ValueError, KeyError, TypeError):
            raise Invalid("O KScreen não respondeu de forma verificável.") from None

    @staticmethod
    def _mode(name):
        size, _, rate = name.partition("@")
        return f"{size}@{round(float(rate))}"

    @staticmethod
    def _enabled(output):
        # Algumas saídas omitem o campo; uma saída desligada tem prioridade zero.
        return bool(output.get("enabled", output.get("priority", 0) > 0))

    def capture(self):
        layout = []
        for output in self._outputs():
            modes = {m["id"]: m["name"] for m in output["modes"]}
            current = modes.get(output.get("currentModeId")) or next(iter(modes.values()))
            layout.append({"name": output["name"], "enabled": self._enabled(output),
                           "mode": self._mode(current), "x": output["pos"]["x"], "y": output["pos"]["y"],
                           "scale": round(float(output.get("scale", 1)), 2),
                           "rotation": ROTATIONS.get(output.get("rotation", 1), "none"),
                           "priority": int(output.get("priority", 0))})
        layout.sort(key=lambda item: item["name"])
        return structured.canonical("layout", structured.encode(layout))

    def read(self, desired):
        wanted = {o["name"]: o for o in json.loads(desired)}
        outputs = {o["name"]: o for o in self._outputs()}
        current = self.capture()
        if set(wanted) != set(outputs):
            return current, "As telas conectadas não são as mesmas da origem: " + ", ".join(sorted(wanted))
        for name, item in wanted.items():
            if item["mode"] not in {self._mode(m["name"]) for m in outputs[name]["modes"]}:
                return current, f"{name} não oferece o modo {item['mode']}."
        # Saídas desligadas não têm posição ou modo comparáveis.
        merged = [wanted[o["name"]] if not o["enabled"] and not wanted[o["name"]]["enabled"] else o
                  for o in json.loads(current)]
        return structured.encode(merged), ""

    def apply(self, desired, images):
        args = []
        for output in json.loads(structured.canonical("layout", desired)):
            prefix = f"output.{output['name']}."
            if not output["enabled"]:
                args.append(prefix + "disable")
                continue
            args += [prefix + "enable", prefix + f"mode.{output['mode']}",
                     prefix + f"position.{output['x']},{output['y']}", prefix + f"scale.{output['scale']}",
                     prefix + f"rotation.{output['rotation']}"]
            if output["priority"]:
                args.append(prefix + f"priority.{output['priority']}")
        self.run("kscreen-doctor", *args)
        time.sleep(self.context.settle)


class Audio(Adapter):
    KINDS = {"audio:output": "sink", "audio:input": "source"}

    def _devices(self):
        kind = self.KINDS[self.item_id]
        try:
            found = json.loads(self.run("pactl", "--format=json", "list", kind + "s"))
            devices = {d["name"]: d for d in found}
            # Nomes repetidos tornariam o alvo dos comandos indeterminado.
            return {name: d for name, d in devices.items() if sum(x["name"] == name for x in found) == 1}
        except (ValueError, KeyError, TypeError):
            raise Invalid("O servidor de áudio não respondeu de forma verificável.") from None

    def capture(self):
        kind = self.KINDS[self.item_id]
        name = self.run("pactl", "get-default-" + kind)
        device = self._devices().get(name)
        if device is None or name.endswith(".monitor"):
            raise Invalid("Não há dispositivo de áudio padrão para capturar.")
        levels = [int(str(c["value_percent"]).rstrip("%")) for c in device["volume"].values()]
        return structured.canonical("audio", structured.encode(
            {"device": name, "volume": min(100, max(levels)), "muted": bool(device["mute"])}))

    def read(self, desired):
        wanted = json.loads(desired)["device"]
        if wanted not in self._devices():
            return "", f"Dispositivo de áudio ausente no destino: {wanted}"
        try:
            return self.capture(), ""
        except Invalid:
            return "", ""

    def apply(self, desired, images):
        value = json.loads(structured.canonical("audio", desired))
        kind = self.KINDS[self.item_id]
        self.run("pactl", f"set-default-{kind}", value["device"])
        self.run("pactl", f"set-{kind}-volume", value["device"], f"{value['volume']}%")
        self.run("pactl", f"set-{kind}-mute", value["device"], "1" if value["muted"] else "0")


def _local_image(uri):
    """Caminho local de uma URI file:// ou caminho absoluto; pacotes do sistema viram sua maior imagem."""
    url = urlsplit(uri)
    path = Path(unquote(url.path))
    if url.scheme not in ("", "file") or url.netloc or not path.is_absolute() or ".." in path.parts:
        raise Invalid("Imagem com origem não suportada.")
    if path.is_dir():
        images = [p for p in (path / "contents/images").glob("*") if p.suffix.lower() in (".png", ".jpg", ".jpeg")]
        if not images:
            raise Invalid("Pacote de papel de parede sem imagem reconhecida.")
        path = max(images, key=lambda p: p.stat().st_size)
    return path


class ImageSetting(Adapter):
    """Base para imagens cujo valor no preset é o digest de um recurso."""

    def current_uri(self):
        raise NotImplementedError

    def capture(self):
        uri = self.current_uri()
        if not uri:
            return "default"
        return self.context.add_image(read_regular(_local_image(uri), MAX_IMAGE))

    def read(self, desired):
        uri = self.current_uri()
        if not uri:
            return "default", ""
        try:
            data = read_regular(_local_image(uri), MAX_IMAGE)
            digest = self.context.digest(data)
            # Na origem a imagem ainda tem metadados: comparar também a versão normalizada.
            if digest != desired and self.context.digest(clean_image(data)[0]) == desired:
                digest = desired
        except (OSError, Invalid):
            return "outra imagem", ""
        return digest, ""

    def snapshot(self):
        return self.current_uri()


class LockWallpaper(ImageSetting):
    def path(self):
        return self.context.config / "kscreenlockerrc"

    def current_uri(self):
        file = local_state.read_optional(self.path())
        parser = _ini(file.data if file else b"")
        return parser.get(IMAGE_GROUP, "Image", fallback="") if parser.has_section(IMAGE_GROUP) else ""

    def _write(self, uri):
        before = local_state.read_optional(self.path())
        with TemporaryDirectory(prefix="configurador-lock-") as folder:
            temp = Path(folder) / "kscreenlockerrc"
            if before is not None:
                temp.write_bytes(before.data)
            group = ["--group", "Greeter", "--group", "Wallpaper", "--group", "org.kde.image", "--group", "General"]
            args = ["kwriteconfig6", "--file", str(temp), *group, "--key", "Image"]
            self.run(*args, *(["--delete", ""] if not uri else [uri]))
            data = read_regular(temp, local_state.MAX_CONFIG)
        after = local_state.File(data, before.mode if before else 0o600)
        if after != before:
            local_state.ensure_parent(self.path())
            local_state.replace(self.path(), before, after)

    def apply(self, desired, images):
        self._write("" if desired == "default" else self.context.install(desired, images[desired]))

    def restore(self, state):
        self._write(state)


class LoginScreen(ImageSetting):
    """Somente o plasmalogin. A escrita em /etc passa pelo auxiliar administrativo fixo."""

    def current_uri(self):
        path = self.context.login_config
        parser = _ini(read_regular(path, 256 * 1024) if path.is_file() else b"")
        return parser.get(IMAGE_GROUP, "Image", fallback="") if parser.has_section(IMAGE_GROUP) else ""

    def read(self, desired):
        current, problem = super().read(desired)
        if current != desired and not self.context.helper("login"):
            problem = "Instale o pacote nativo da aplicação para alterar a tela de login (plasmalogin)."
        return current, problem

    def apply(self, desired, images):
        data = b"" if desired == "default" else images[desired]
        self.context.authorize("login", {"action": "set", "sha256": self.context.digest(data),
                                         "size": len(data)}, data)

    def restore(self, state):
        self.context.authorize("login", {"action": "restore"})


ADAPTERS = {
    "shell:panels": Panels,
    "shell:desktop_widgets": DesktopWidgets,
    "windows:rules": WindowRules,
    "display:layout": Layout,
    "audio:output": Audio,
    "audio:input": Audio,
    "login:lock_wallpaper": LockWallpaper,
    "login:screen": LoginScreen,
}
IMAGE_ITEMS = frozenset({"login:lock_wallpaper", "login:screen"})


class Context:
    def __init__(self, config, images, run, *, warnings=None):
        self.config, self.images, self.run = Path(config), Path(images), run
        self.home = Path.home()
        self.user_plasmoids = self.home / ".local/share/plasma/plasmoids"
        self.login_config = LOGIN_CONFIG
        self.helper = programs.root_helper
        self.authorize = programs.authorize
        self.resources = {}
        self.warnings = warnings if warnings is not None else []
        self.settle = 2

    def warn(self, message):
        if message not in self.warnings:
            self.warnings.append(message)

    @staticmethod
    def digest(data):
        from hashlib import sha256
        return sha256(data).hexdigest()

    def add_image(self, data):
        cleaned, media_type = clean_image(data)
        digest = self.digest(cleaned)
        self.resources[digest] = {"media_type": media_type, "base64": base64.b64encode(cleaned).decode("ascii")}
        return digest

    def install(self, digest, data):
        text(digest, r"[0-9a-f]{64}")
        if len(data) > MAX_IMAGE or self.digest(data) != digest:
            raise Invalid("Conteúdo da imagem divergente do nome verificado.")
        local_state.ensure_private(self.images)
        path = self.images / (digest + image_extension(data))
        desired = local_state.File(data, 0o600)
        existing = local_state.read(path, MAX_IMAGE)
        if existing is None:
            local_state.replace(path, None, desired, MAX_IMAGE)
        elif existing != desired:
            raise Invalid("Um recurso local com esse nome não corresponde ao conteúdo verificado.")
        return path.as_uri()

    def adapter(self, item_id):
        return ADAPTERS[item_id](self, item_id)


def discover_live(inventory, context, on_item=lambda item_id: None):
    """Capturar o que os serviços da sessão informam; ausências viram avisos."""
    for item_id in ADAPTERS:
        on_item(item_id)
        try:
            value = context.adapter(item_id).capture()
        except (Invalid, OSError, ValueError, KeyError, TypeError, configparser.Error, StopIteration) as error:
            reason = str(error) if isinstance(error, Invalid) else "consulta indisponível."
            context.warn(f"{item_id}: {reason}")
            continue
        if item_id in ("shell:desktop_widgets", "windows:rules") and value == "[]":
            continue
        inventory.preferences[item_id] = value
    inventory.resources.update(context.resources)
