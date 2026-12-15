"""Composição determinística de perfis (base -> variação -> escolhas da execução)."""

from dataclasses import dataclass
import os
from pathlib import Path

from .core import LABELS
from .presets import validate
from .security import Invalid, relative_json_path

MAX_DEPTH = 16


@dataclass(frozen=True)
class ResolvedPreset:
    effective: dict
    source: dict
    chain: tuple[str, ...]
    origins: dict[str, str]
    removed: dict[str, tuple[str, ...]]
    warnings: tuple[str, ...]


@dataclass(frozen=True)
class RuntimeChoices:
    preferences: frozenset[str] | None = None
    packages: frozenset[str] | None = None
    exclude_preferences: frozenset[str] = frozenset()
    exclude_packages: frozenset[str] = frozenset()


def _label(doc, path):
    if path is not None:
        return Path(path).name
    if doc["schema_version"] == 2:
        return doc["profile"]
    return "preset"


def _key(path):
    return os.path.normpath(os.path.abspath(str(path)))


def resolve(doc, *, path=None, loader=None, max_depth=MAX_DEPTH):
    """Resolve v1 ou v2 na ordem base -> variação, rejeitando ciclos."""
    validate(doc)
    if doc["schema_version"] == 1:
        label = _label(doc, path)
        origins = {f"kde:{k}": label for k in doc["modules"]["kde"]}
        origins.update({f"program:{p['name']}": label for p in doc["programs"]})
        return ResolvedPreset(
            effective=doc,
            source=doc,
            chain=(label,),
            origins=origins,
            removed={"kde": (), "programs": ()},
            warnings=(),
        )

    layers = []
    visited = set()
    current_doc = doc
    current_path = Path(path) if path is not None else None
    while True:
        if len(layers) >= max_depth:
            raise Invalid("Cadeia de herança excede o limite suportado.")
        if current_path is not None:
            norm = _key(current_path)
            if norm in visited:
                raise Invalid("Herança circular detectada nos presets.")
            visited.add(norm)
        elif current_doc["schema_version"] == 2:
            mem_key = f"profile:{current_doc['profile']}"
            if mem_key in visited:
                raise Invalid("Herança circular detectada nos presets.")
            visited.add(mem_key)

        layers.append((_label(current_doc, current_path), current_doc))
        base_ref = current_doc.get("base")
        if base_ref is None:
            break
        relative_json_path(base_ref)
        if loader is None:
            raise Invalid("Carregador indisponível para resolver a base do preset.")
        if current_path is not None:
            next_path = current_path.parent / base_ref
            if _key(next_path) in visited:
                raise Invalid("Herança circular detectada nos presets.")
            current_doc = validate(loader(next_path))
            current_path = next_path
        else:
            next_path = Path(base_ref)
            current_doc = validate(loader(next_path))
            current_path = next_path

    layers.reverse()
    kde = {}
    programs_map = {}
    resources = {}
    origins = {}
    removed_kde = []
    removed_programs = []
    warnings = []
    env = layers[0][1]["environment"]
    chain = tuple(label for label, _ in layers)

    for label, layer in layers:
        layer_env = layer["environment"]
        if layer_env["distribution"] != env["distribution"] or layer_env["plasma"] != env["plasma"]:
            warnings.append(
                f"Camada '{label}' difere do ambiente herdado "
                f"({env['distribution']}/{env['plasma']} -> {layer_env['distribution']}/{layer_env['plasma']})."
            )
        env = layer_env

        if layer["schema_version"] == 2:
            for key in layer["removals"]["kde"]:
                if key in kde:
                    del kde[key]
                    if key not in removed_kde:
                        removed_kde.append(key)
                    if key == "wallpaper":
                        resources = {}
                    origins.pop(f"kde:{key}", None)
                else:
                    warnings.append(f"Remoção de '{key}' em '{label}' não encontrou item herdado.")
            for name in layer["removals"]["programs"]:
                if name in programs_map:
                    del programs_map[name]
                    if name not in removed_programs:
                        removed_programs.append(name)
                    origins.pop(f"program:{name}", None)
                else:
                    warnings.append(f"Remoção de '{name}' em '{label}' não encontrou programa herdado.")

        for key, value in layer["modules"]["kde"].items():
            if key in kde:
                origins[f"kde:{key}"] = f"{label} (substituiu {origins[f'kde:{key}']})"
            else:
                origins[f"kde:{key}"] = label
            kde[key] = value
            if key == "wallpaper":
                resources = {} if value == "default" else {value: layer["resources"][value].copy()}

        for prog in layer["programs"]:
            name = prog["name"]
            if name in programs_map:
                origins[f"program:{name}"] = f"{label} (substituiu {origins[f'program:{name}']})"
            else:
                origins[f"program:{name}"] = label
            programs_map[name] = prog.copy()

    if not kde and not programs_map:
        raise Invalid("O preset efetivo resultante não possui preferências nem programas.")

    effective = validate({
        "schema_version": 1,
        "environment": env.copy(),
        "modules": {"kde": {k: kde[k] for k in sorted(kde)}},
        "programs": [programs_map[name] for name in sorted(programs_map)],
        "resources": resources,
    })
    return ResolvedPreset(
        effective=effective,
        source=doc,
        chain=chain,
        origins=origins,
        removed={"kde": tuple(removed_kde), "programs": tuple(removed_programs)},
        warnings=tuple(warnings),
    )


def apply_runtime_choices(resolved, choices):
    """Aplica escolhas da execução sobre o preset efetivo (base -> variação -> execução)."""
    eff = resolved.effective
    all_prefs = frozenset(eff["modules"]["kde"].keys())
    all_pkgs = frozenset(item["name"] for item in eff["programs"])

    if choices.preferences is not None:
        if not choices.preferences <= all_prefs:
            raise Invalid("Preferência selecionada não pertence ao preset efetivo.")
        selected_prefs = choices.preferences - choices.exclude_preferences
    else:
        selected_prefs = all_prefs - choices.exclude_preferences

    if choices.packages is not None:
        if not choices.packages <= all_pkgs:
            raise Invalid("Programa selecionado não pertence ao preset efetivo.")
        selected_pkgs = choices.packages - choices.exclude_packages
    else:
        selected_pkgs = all_pkgs - choices.exclude_packages

    if not selected_prefs and not selected_pkgs:
        raise Invalid("Nenhuma preferência ou programa restou após as escolhas da execução.")

    kde = {k: eff["modules"]["kde"][k] for k in sorted(selected_prefs)}
    programs = [item.copy() for item in eff["programs"] if item["name"] in selected_pkgs]
    wallpaper = kde.get("wallpaper")
    resources = {wallpaper: eff["resources"][wallpaper].copy()} if wallpaper and wallpaper != "default" else {}
    chosen = validate({
        "schema_version": 1,
        "environment": eff["environment"].copy(),
        "modules": {"kde": kde},
        "programs": programs,
        "resources": resources,
    })
    return selected_prefs, selected_pkgs, chosen


def format_summary(resolved):
    """Formata o resumo legível do preset efetivo para GUI e terminal."""
    lines = [f"Cadeia de composição: {' -> '.join(resolved.chain)}"]
    env = resolved.effective["environment"]
    lines.append(
        f"Ambiente efetivo: {env['distribution']} / {env['architecture']} · "
        f"{env['desktop']} / {env['session']} · Plasma {env['plasma']}"
    )
    kde = resolved.effective["modules"]["kde"]
    if kde:
        lines.append("Preferências efetivas:")
        for key, value in kde.items():
            shown = ("Padrão do Plasma" if value == "default" else f"Imagem ({value[:12]}…)") if key == "wallpaper" else value
            lines.append(f"  - {LABELS[key]}: {shown} [origem: {resolved.origins.get(f'kde:{key}', '?')}]")
    programs = resolved.effective["programs"]
    if programs:
        lines.append(f"Programas efetivos ({len(programs)}):")
        for prog in programs:
            origin = prog["repository"] or prog["origin"]
            lines.append(
                f"  - {prog['name']} {prog['version']} ({origin}) "
                f"[origem: {resolved.origins.get(f'program:{prog['name']}', '?')}]"
            )
    if resolved.removed["kde"] or resolved.removed["programs"]:
        lines.append("Itens herdados removidos por variação:")
        for key in resolved.removed["kde"]:
            lines.append(f"  - Preferência removida: {LABELS.get(key, key)}")
        for name in resolved.removed["programs"]:
            lines.append(f"  - Programa removido: {name}")
    if resolved.warnings:
        lines.append("Avisos de composição:")
        lines.extend(f"  - {w}" for w in resolved.warnings)
    return "\n".join(lines)
