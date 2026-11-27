"""Orquestração da captura, independente da interface."""

from dataclasses import asdict
import os

from . import adapters
from .core import Inventory
from .presets import validate
from .security import Invalid


def discover(icons, font, screens, backend):
    if os.geteuid() == 0:
        raise Invalid("Abra o configurador como usuário comum.")
    result = Inventory(adapters.environment())
    if not result.environment.supported or backend != "wayland":
        result.warnings.append("Captura disponível em Arch/CachyOS x86_64 com Plasma 6 em Wayland.")
        return result
    # A janela pode já existir quando um preset altera kdeglobals. Um novo
    # cliente Qt lê o valor efetivo em vez de reutilizar caches da janela.
    try:
        fresh = adapters.qt_state()
        icons, font, screens = fresh["icons"], fresh["font"], fresh["screens"]
    except (Invalid, KeyError):
        icons, font, screens = "", "", 0
        result.warnings.append("Estado efetivo do Qt indisponível; preferências dependentes foram excluídas.")
    adapters.preferences(result, icons, font, screens)
    adapters.packages(result)
    return result


def review(inventory, selection):
    if (not inventory.environment.supported or not selection.preferences <= inventory.preferences.keys()
            or not selection.packages <= inventory.packages.keys()
            or not selection.confirmed_aur <= selection.packages):
        raise Invalid("Seleção incompatível com o diagnóstico.")
    preferences = {key: inventory.preferences[key] for key in sorted(selection.preferences)}
    programs = []
    for name in sorted(selection.packages):
        item = asdict(inventory.packages[name])
        if name in selection.confirmed_aur:
            if item["origin"] != "external":
                raise Invalid("Somente um pacote externo pode receber confirmação de origem AUR.")
            item["origin"] = "aur-user-confirmed"
        programs.append(item)
    resources = {k: v.copy() for k, v in inventory.resources.items() if k == preferences.get("wallpaper")}
    return validate({"schema_version": 1, "environment": inventory.environment.portable(),
                     "modules": {"kde": preferences}, "programs": programs, "resources": resources})
