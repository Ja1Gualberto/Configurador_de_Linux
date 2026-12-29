"""Adaptadores de leitura para Arch/CachyOS, pacman e KDE Wayland."""

import base64
from hashlib import sha256
import json
import os
from pathlib import Path
import platform
import pwd
import re
import shutil
import subprocess
import sys
from urllib.parse import unquote, urlsplit

from .core import Capabilities, Environment, Package
from .images import clean_image
from .security import FONT, MAX_IMAGE, NAME, THEME, VERSION, Invalid, read_regular, text


CAPABILITIES = {"kde": Capabilities(), "pacman": Capabilities()}
TOOLS = ("pacman", "yay", "busctl", "plasma-apply-colorscheme")


def query(*args, overrides=None, timeout=15):
    try:
        result = subprocess.run(args, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                stdin=subprocess.DEVNULL, check=True, timeout=timeout,
                                env={**os.environ, "LC_ALL": "C", **(overrides or {})}, text=True)
        return result.stdout.strip()
    except (OSError, subprocess.SubprocessError, UnicodeError):
        raise Invalid("Consulta local indisponível.") from None


def environment(run=query):
    try:
        distro = platform.freedesktop_os_release().get("ID", "")
    except OSError:
        distro = ""
    try:
        name, version = run("pacman", "-Q", "plasma-workspace").split()
        plasma = text(version, VERSION) if name == "plasma-workspace" else ""
    except ValueError:
        plasma = ""
    return Environment(distro, platform.machine(), os.getenv("XDG_CURRENT_DESKTOP", ""),
                       os.getenv("XDG_SESSION_TYPE", ""), pwd.getpwuid(os.getuid()).pw_name,
                       str(Path.home()), {cmd: bool(shutil.which(cmd)) for cmd in TOOLS}, plasma)


def qt_state(run=query):
    try:
        info = json.loads(run(sys.executable, "-m", "configurador_linux.qt_state"))
        if info["platform"] != "wayland":
            raise Invalid()
        return info
    except (TypeError, KeyError, ValueError):
        raise Invalid("Não foi possível verificar o estado Qt em Wayland.") from None


def packages(inventory, run=query):
    try:
        installed = run("pacman", "-Q").splitlines()
    except Invalid:
        inventory.warnings.append("Não foi possível inventariar os pacotes instalados.")
        return
    try:
        inventory.explicit = set(run("pacman", "-Qqe").split())
    except Invalid:
        inventory.warnings.append("Não foi possível separar os programas instalados por você das dependências.")
    repos = {}
    try:
        sync = run("pacman", "-Sl").splitlines()
        if not sync:
            raise Invalid()
        for line in sync:
            repo, name, version, *_ = line.split()
            repos.setdefault(name, []).append((repo, version))
        fallback = "external"
    except ValueError:
        repos.clear()
        fallback = "unknown"
        inventory.warnings.append("Bases locais indisponíveis: origem dos pacotes desconhecida.")
    rejected = 0
    for line in installed:
        try:
            name, version = line.split()
            text(name, NAME)
            text(version, VERSION)
            matches = [repo for repo, candidate in repos.get(name, ()) if candidate == version]
            if len(matches) == 1:
                origin, repo = "repository", text(matches[0], NAME)
            else:
                origin, repo = ("unknown" if name in repos else fallback), None
            inventory.packages[name] = Package(name, version, origin, repo)
        except ValueError:
            rejected += 1
    if rejected:
        inventory.warnings.append(f"{rejected} entrada(s) de pacote excluída(s) por formato suspeito.")


def _screen_image(run, index):
    values = json.loads(run("busctl", "--user", "--json=short", "call", "org.kde.plasmashell",
                            "/PlasmaShell", "org.kde.PlasmaShell", "wallpaper", "u", str(index)))["data"][0]
    if values["wallpaperPlugin"]["data"] != "org.kde.image":
        raise Invalid("Plugin de papel de parede não suportado.")
    image = values["Image"]["data"]
    if image == "" and values["ImageDefault"]["data"] == "":
        return ""
    return image


def wallpaper(run, screens, root, *, warnings=None):
    """Capturar a imagem da primeira tela; na aplicação ela é replicada em todas."""
    if not 1 <= screens <= 8:
        raise Invalid("Papel de parede: número de telas não suportado.")
    try:
        image = _screen_image(run, 0)
        if warnings is not None and any(_screen_image(run, i) != image for i in range(1, screens)):
            warnings.append("Telas com imagens diferentes: somente a da primeira foi capturada.")
        if not image:
            return "default", {}
        url = urlsplit(image)
        if url.scheme not in ("", "file") or url.netloc or url.query or url.fragment:
            raise Invalid("Somente imagem local é suportada.")
        path = Path(unquote(url.path))
        if ".." in path.parts or not path.is_absolute():
            raise Invalid("Caminho de imagem não suportado.")
        if path.is_dir():  # pacote de papel de parede, do sistema ou do usuário
            choices = [p for p in (path / "contents/images").glob("*")
                       if p.suffix.lower() in (".png", ".jpg", ".jpeg")]
            if not choices:
                raise Invalid("Pacote de papel de parede sem imagem reconhecida.")
            path = max(choices, key=lambda p: p.stat().st_size)
        if path.suffix.lower() not in {".png", ".jpg", ".jpeg"}:
            raise Invalid("Formato de imagem não suportado.")
        data, media_type = clean_image(read_regular(path, MAX_IMAGE))
        digest = sha256(data).hexdigest()
        return digest, {digest: {"media_type": media_type, "base64": base64.b64encode(data).decode("ascii")}}
    except (KeyError, IndexError, AttributeError, TypeError, ValueError, OSError) as error:
        if isinstance(error, Invalid):
            raise
        raise Invalid("Papel de parede excluído: plugin, caminho ou imagem fora da cobertura.") from None


def preferences(inventory, icons, font, screens, run=query, root=Path("/usr/share/wallpapers")):
    try:
        inventory.preferences["colors"], _ = colors(run)
    except Invalid:
        inventory.warnings.append("Esquema de cores ausente, suspeito ou não reconhecido.")
    for key, value, pattern, label in (("icons", icons, THEME, "Tema de ícones"),
                                       ("font", font, FONT, "Fonte geral")):
        try:
            inventory.preferences[key] = text(value, pattern)
        except Invalid:
            inventory.warnings.append(f"{label}: valor ausente ou suspeito excluído.")
    try:
        value, resources = wallpaper(run, screens, root, warnings=inventory.warnings)
        inventory.preferences["wallpaper"] = value
        inventory.resources.update(resources)
    except Invalid as error:
        inventory.warnings.append(str(error))


def colors(run=query):
    out = run("plasma-apply-colorscheme", "--list-schemes")
    current = re.findall(r"^[ \t]*\*[ \t]+(.+?) \(current color scheme\)$", out, re.M)
    if len(current) != 1:
        raise Invalid("Esquema atual não identificado.")
    names = re.findall(r"^[ \t]*\*[ \t]+(.+?)(?: \(current color scheme\))?$", out, re.M)
    return text(current[0], THEME), frozenset(names)
