"""Orquestração da captura, independente da interface."""

from dataclasses import asdict
import os

from . import adapters, live, module_adapters, profiles, references
from .core import Inventory, Selection
from .kde_apply import Destination
from .presets import image_digests, validate
from .security import Invalid


# Etapas anunciadas durante o diagnóstico, na ordem em que acontecem.
STEPS = (
    "Sistema e ambiente gráfico",
    "Cores, ícones, fonte e papel de parede",
    "Aplicativos, teclado e área de trabalho",
    "Painéis e widgets",
    "Regras de janelas",
    "Monitores",
    "Áudio",
    "Telas de bloqueio e login",
    "Programas instalados",
    "Comparação e conclusão",
)
LIVE_STEPS = {"shell": 3, "windows": 4, "display": 5, "audio": 6, "login": 7}


def discover(icons, font, screens, backend, *, reference=None, progress=None):
    report = progress or (lambda step: None)
    report(0)
    if os.geteuid() == 0:
        raise Invalid("Abra o configurador como usuário comum.")
    result = Inventory(adapters.environment())
    if not result.environment.supported or backend != "wayland":
        result.warnings.append("Captura disponível em Arch/CachyOS x86_64 com Plasma 6 em Wayland.")
        return result
    # A janela pode já existir quando um preset altera kdeglobals. Um novo
    # cliente Qt lê o valor efetivo em vez de reutilizar caches da janela.
    report(1)
    try:
        fresh = adapters.qt_state()
        icons, font, screens = fresh["icons"], fresh["font"], fresh["screens"]
    except (Invalid, KeyError):
        icons, font, screens = "", "", 0
        result.warnings.append("Estado efetivo do Qt indisponível; preferências dependentes foram excluídas.")
    adapters.preferences(result, icons, font, screens)
    report(2)
    module_adapters.discover_modules(result)
    discover_live(result, report)
    report(8)
    adapters.packages(result)
    report(9)
    references.compare_inventory(result, baseline=reference)
    return result


def discover_live(inventory, report=lambda step: None):
    target = Destination()
    live.discover_live(inventory, live.Context(target.config, target.images, adapters.query,
                                               warnings=inventory.warnings),
                       lambda item_id: report(LIVE_STEPS[item_id.split(":", 1)[0]]))


def _build_payload(inventory, selection):
    if (not inventory.environment.supported or not selection.preferences <= inventory.preferences.keys()
            or not selection.packages <= inventory.packages.keys()
            or not selection.confirmed_aur <= selection.packages):
        raise Invalid("Seleção incompatível com o diagnóstico.")
    flat_prefs = {key: inventory.preferences[key] for key in sorted(selection.preferences)}
    modules = profiles.unflatten_modules(flat_prefs)
    programs = []
    for name in sorted(selection.packages):
        item = asdict(inventory.packages[name])
        if name in selection.confirmed_aur:
            if item["origin"] != "external":
                raise Invalid("Somente um pacote externo pode receber confirmação de origem AUR.")
            item["origin"] = "aur-user-confirmed"
        programs.append(item)
    wanted = image_digests(modules)
    resources = {k: v.copy() for k, v in inventory.resources.items() if k in wanted}
    return modules, programs, resources


def review(inventory, selection):
    modules, programs, resources = _build_payload(inventory, selection)
    has_extended = any(mod != "kde" and vals for mod, vals in modules.items())
    if has_extended:
        return validate({
            "schema_version": 2,
            "profile": "captura",
            "base": None,
            "environment": inventory.environment.portable(),
            "modules": modules,
            "programs": programs,
            "resources": resources,
            "removals": {"kde": [], "programs": []},
        })
    return validate({"schema_version": 1, "environment": inventory.environment.portable(),
                     "modules": {"kde": modules["kde"]}, "programs": programs, "resources": resources})


def review_profile(inventory, selection, *, profile, base=None, removals_kde=(),
                   removals_programs=(), removals_modules=None):
    modules, programs, resources = _build_payload(inventory, selection)
    removals = {
        "kde": sorted(set(removals_kde)),
        "programs": sorted(set(removals_programs)),
    }
    if removals_modules:
        removals["modules"] = {
            mod: sorted(set(keys)) for mod, keys in sorted(removals_modules.items()) if keys
        }
    return validate({
        "schema_version": 2,
        "profile": profile,
        "base": base,
        "environment": inventory.environment.portable(),
        "modules": modules,
        "programs": programs,
        "resources": resources,
        "removals": removals,
    })


def selection_from_preset(inventory, preset):
    """Mapeia itens de um preset (v1 ou v2) sobre o inventário atual para recaptura."""
    validate(preset)
    wanted_prefs = set(profiles.flatten_modules(preset).keys())
    wanted_progs = {item["name"]: item for item in preset["programs"]}
    prefs = frozenset(k for k in wanted_prefs if k in inventory.preferences)
    pkgs = frozenset(name for name in wanted_progs if name in inventory.packages)
    confirmed_aur = frozenset(
        name for name in pkgs
        if wanted_progs[name]["origin"] == "aur-user-confirmed"
        and inventory.packages[name].origin == "external"
    )
    missing = []
    for key in sorted(wanted_prefs - prefs):
        missing.append(f"Preferência '{key}' do preset anterior não foi detectada no estado atual.")
    for name in sorted(wanted_progs.keys() - pkgs):
        missing.append(f"Programa '{name}' do preset anterior não está instalado no estado atual.")
    return Selection(prefs, pkgs, confirmed_aur), tuple(missing)
