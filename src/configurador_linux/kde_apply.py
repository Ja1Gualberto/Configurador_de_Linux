"""Adaptador de aplicação: operações fixas, sem shell, rede ou elevação."""

from dataclasses import dataclass
from hashlib import sha256
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import unquote, urlsplit

from PySide6.QtGui import QFont

from . import adapters, live, local_state, module_adapters
from .core import Capabilities
from .images import image_extension
from .security import MAX_IMAGE, Invalid, read_regular, text

GLOBALS = frozenset({"colors", "icons", "font"})
SHELL = ("busctl", "--user", "call", "org.kde.plasmashell", "/PlasmaShell", "org.kde.PlasmaShell")
SYSTEM_WALLPAPERS = Path("/usr/share/wallpapers")


def xdg(key, default):
    return Path(os.environ.get(key) or default)


@dataclass(frozen=True)
class Wallpaper:
    image: str
    stamp: str
    digest: str | None
    others: tuple = ()  # (imagem, digest) das telas além da primeira

    def __post_init__(self):
        object.__setattr__(self, "others", tuple(tuple(item) for item in self.others))

    def screens(self):
        return ((self.image, self.digest), *self.others)


class Destination:
    capabilities = Capabilities(capture=False, plan=True, apply=True, verify=True)

    def __init__(self, config=None, data=None, state=None, run=adapters.query):
        home = Path.home()
        self.config = config if config is not None else xdg("XDG_CONFIG_HOME", home / ".config")
        product = (data if data is not None else xdg("XDG_DATA_HOME", home / ".local/share")) / "configurador-linux"
        self.images = product / "wallpapers"
        self.presets = product / "presets"  # adicionados pelo usuário à galeria
        self.backups = local_state.Backups((state if state is not None else
                                           xdg("XDG_STATE_HOME", home / ".local/state"))
                                          / "configurador-linux" / "backups")
        self.run = run
        self.extended = module_adapters.ExtendedDestination(self.config, run=self.run)
        self.live_context = live.Context(self.config, self.images, self.run)

    def live(self, item_id):
        # Na aplicação, a imagem já presente pode ser pessoal: é apenas comparada.
        return self.live_context.adapter(item_id)

    def read_extended_file(self, rel):
        return self.extended.read_file(rel)

    def read_extended_values(self, requested):
        return self.extended.read_values(requested)

    def write_extended_file(self, rel, before, requested):
        return self.extended.write_file_items(rel, before, requested)

    def restore_extended_file(self, rel, expected, desired):
        return self.extended.restore_file(rel, expected, desired)

    def extended_file_for(self, item_id):
        return self.extended.file_for(item_id)

    def identity(self):
        if os.geteuid() == 0:
            raise Invalid("Execute como usuário comum.")
        env = adapters.environment(self.run)
        if not env.supported:
            raise Invalid("Destino deve ser Arch/CachyOS x86_64 com KDE Plasma 6 em Wayland.")
        return {**env.portable(), "uid": os.getuid(), "home": env.home, "config": str(self.config),
                "images": str(self.images)}

    def qt(self):
        return adapters.qt_state(self.run)

    def globals(self):
        return local_state.read(self.config / "kdeglobals")

    def plasma_file(self):
        return local_state.read(self.config / "plasma-org.kde.plasma.desktop-appletsrc")

    def sections(self, requested, qt):
        current = {}
        problems = {}
        for key, value in requested.items():
            try:
                if key == "colors":
                    current[key], names = adapters.colors(self.run)
                    if value not in names:
                        problems[key] = "O esquema não está instalado no destino."
                elif key == "icons":
                    current[key] = qt["icons"]
                    if value != current[key] and not any(
                        (Path(path) / value / "index.theme").is_file()
                        for path in qt["icon_paths"] if Path(path).is_absolute()
                    ):
                        problems[key] = "O tema de ícones não está instalado no destino."
                elif key == "font":
                    current[key] = qt["font"]
                    font = QFont()
                    if not font.fromString(value) or font.family().casefold() not in {
                        f.casefold() for f in qt["families"]
                    }:
                        problems[key] = "A família ou a descrição da fonte não está disponível no destino."
            except (Invalid, OSError):
                problems[key] = "Não foi possível verificar a preferência no destino."
        return current, problems

    def write_globals(self, before, requested):
        with TemporaryDirectory(prefix="configurador-kde-") as folder:
            path = Path(folder) / "kdeglobals"
            if before is not None:
                path.write_bytes(before.data)
            # O Plasma não recebe notificações de uma edição ainda não publicada.
            isolated = {"XDG_CONFIG_HOME": folder, "DBUS_SESSION_BUS_ADDRESS": "unix:path=" + folder + "/no-bus"}
            if "colors" in requested:
                self.run("plasma-apply-colorscheme", requested["colors"], overrides=isolated)
            for key, group, name in (("icons", "Icons", "Theme"), ("font", "General", "font")):
                if key in requested:
                    self.run("kwriteconfig6", "--file", str(path), "--group", group, "--key", name,
                             requested[key], overrides=isolated)
            data = read_regular(path, local_state.MAX_CONFIG)
            new = local_state.File(data, before.mode if before else 0o600)
            if new != before:
                self.restore_globals(before, new)
            return new

    def restore_globals(self, expected, desired):
        if expected != desired:
            local_state.replace(self.config / "kdeglobals", expected, desired)

    def image_path(self, image):
        try:
            url = urlsplit(image)
        except ValueError:
            raise Invalid("URL de papel de parede inválida.") from None
        path = Path(unquote(url.path))
        if (url.scheme not in ("", "file") or url.netloc or url.query or url.fragment
                or not path.is_absolute() or ".." in path.parts):
            raise Invalid("Papel de parede com origem não suportada.")
        return path

    def image_digest(self, image):
        if not image:
            return None
        path = self.image_path(image)
        # Pacotes de papel de parede do sistema são diretórios imutáveis para o usuário.
        if path.is_relative_to(SYSTEM_WALLPAPERS) and path.is_dir():
            return "pacote-do-sistema"
        return sha256(read_regular(path, MAX_IMAGE)).hexdigest()

    def _screen(self, index):
        out = self.run(*SHELL[:2], "--json=short", *SHELL[2:], "wallpaper", "u", str(index))
        data = json.loads(out)["data"][0]
        if data["wallpaperPlugin"]["data"] != "org.kde.image" or data["DynamicMode"]["data"] != 0:
            raise Invalid("Plugin ou modo dinâmico de papel de parede não suportado.")
        image = data["Image"]["data"]
        if not isinstance(image, str):
            raise Invalid("Estado de papel de parede desconhecido.")
        return data, image, self.image_digest(image)

    def wallpaper(self, qt):
        if not 1 <= qt["screens"] <= 8:
            raise Invalid("Número de telas fora da cobertura do papel de parede.")
        try:
            screens = [self._screen(index) for index in range(qt["screens"])]
            stamp = sha256(json.dumps([data for data, _, _ in screens], sort_keys=True).encode()).hexdigest()
            return Wallpaper(screens[0][1], stamp, screens[0][2], tuple((i, d) for _, i, d in screens[1:]))
        except (KeyError, IndexError, TypeError, OSError, json.JSONDecodeError):
            raise Invalid("Não foi possível verificar o papel de parede atual.") from None

    def install_image(self, digest, data):
        text(digest, r"[0-9a-f]{64}")
        if len(data) > MAX_IMAGE or sha256(data).hexdigest() != digest:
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

    def set_wallpaper(self, expected, expected_file, image, digest, others=None):
        """Sem `others`, a mesma imagem é replicada em todas as telas."""
        wanted = [(image, digest)] * len(expected.screens()) if others is None else [(image, digest), *others]
        if any(self.image_digest(item) != value for item, value in wanted):
            raise Invalid("A imagem local mudou ou está ausente.")
        if self.wallpaper(self.qt()) != expected or self.plasma_file() != expected_file:
            raise Invalid("Papel de parede mudou; gere nova prévia.")
        for index, (item, _) in enumerate(wanted):
            self.run(*SHELL, "setWallpaper", "sa{sv}u", "org.kde.image", "1", "Image", "s", item, str(index))
