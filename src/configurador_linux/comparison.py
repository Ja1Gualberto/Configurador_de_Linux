"""Comparação estruturada entre presets e recaptura explícita revisável."""

from dataclasses import dataclass

from . import profiles, services
from .module_specs import ALL_LABELS, display_value
from .presets import validate


@dataclass(frozen=True)
class DiffItem:
    section: str
    key: str
    status: str
    before: str
    after: str


@dataclass(frozen=True)
class PresetDiff:
    items: tuple[DiffItem, ...]
    warnings: tuple[str, ...] = ()

    @property
    def changed(self):
        return bool(self.items)


def _pref_display(key, value):
    if value is None:
        return ""
    if value == "default" and (key == "wallpaper" or key.startswith("login:")):
        return "Padrão do Plasma"
    return display_value(key, value)


def _program_display(item):
    if item is None:
        return ""
    origin = item["repository"] or item["origin"]
    return f"{item['version']} ({origin})"


def diff_presets(before_doc, after_doc, *, warnings=()):
    """Compara dois presets validados (v1 ou v2) sem executar alterações."""
    validate(before_doc)
    validate(after_doc)
    items = []

    if before_doc["schema_version"] != after_doc["schema_version"]:
        items.append(DiffItem(
            "metadados", "schema_version", "alterado",
            str(before_doc["schema_version"]), str(after_doc["schema_version"]),
        ))

    if before_doc["schema_version"] == 2 or after_doc["schema_version"] == 2:
        for field in ("profile", "base"):
            b_val = str(before_doc.get(field) or "")
            a_val = str(after_doc.get(field) or "")
            if b_val != a_val:
                status = "adicionado" if not b_val else "removido" if not a_val else "alterado"
                items.append(DiffItem("metadados", field, status, b_val, a_val))

    b_env, a_env = before_doc["environment"], after_doc["environment"]
    for field in ("distribution", "architecture", "desktop", "session", "plasma"):
        if b_env[field] != a_env[field]:
            items.append(DiffItem("ambiente", field, "alterado", b_env[field], a_env[field]))

    b_flat = profiles.flatten_modules(before_doc)
    a_flat = profiles.flatten_modules(after_doc)
    for item_id in sorted(b_flat.keys() | a_flat.keys()):
        b_val, a_val = b_flat.get(item_id), a_flat.get(item_id)
        if b_val == a_val:
            continue
        section = "kde" if ":" not in item_id else item_id.split(":", 1)[0]
        status = "adicionado" if b_val is None else "removido" if a_val is None else "alterado"
        items.append(DiffItem(section, item_id, status, _pref_display(item_id, b_val), _pref_display(item_id, a_val)))

    b_progs = {item["name"]: item for item in before_doc["programs"]}
    a_progs = {item["name"]: item for item in after_doc["programs"]}
    for name in sorted(b_progs.keys() | a_progs.keys()):
        b_item, a_item = b_progs.get(name), a_progs.get(name)
        if b_item == a_item:
            continue
        status = "adicionado" if b_item is None else "removido" if a_item is None else "alterado"
        items.append(DiffItem("programa", name, status, _program_display(b_item), _program_display(a_item)))

    b_rem = before_doc.get("removals", {"kde": [], "programs": []})
    a_rem = after_doc.get("removals", {"kde": [], "programs": []})
    for group in ("kde", "programs"):
        b_set, a_set = set(b_rem[group]), set(a_rem[group])
        for entry in sorted(b_set | a_set):
            if entry in b_set and entry in a_set:
                continue
            status = "adicionado" if entry in a_set else "removido"
            items.append(DiffItem(
                "remoções", f"{group}:{entry}", status,
                entry if entry in b_set else "", entry if entry in a_set else "",
            ))
    b_mod_rem = b_rem.get("modules", {})
    a_mod_rem = a_rem.get("modules", {})
    for mod in sorted(b_mod_rem.keys() | a_mod_rem.keys()):
        b_set, a_set = set(b_mod_rem.get(mod, ())), set(a_mod_rem.get(mod, ()))
        for entry in sorted(b_set | a_set):
            if entry in b_set and entry in a_set:
                continue
            status = "adicionado" if entry in a_set else "removido"
            items.append(DiffItem(
                "remoções", f"{mod}:{entry}", status,
                entry if entry in b_set else "", entry if entry in a_set else "",
            ))

    return PresetDiff(tuple(items), tuple(warnings))


def recapture(inventory, selection, previous_doc, *, profile=None, base=None,
              removals_kde=None, removals_programs=None, removals_modules=None):
    """Gera nova captura explícita a partir do inventário e calcula diferenças contra o preset anterior."""
    validate(previous_doc)
    has_extended = any(":" in item_id for item_id in selection.preferences)
    if previous_doc["schema_version"] == 2 or profile is not None or has_extended:
        prof = profile if profile is not None else previous_doc.get("profile", "captura")
        parent = base if base is not None else previous_doc.get("base")
        rem_kde = (removals_kde if removals_kde is not None
                   else previous_doc.get("removals", {}).get("kde", ()))
        rem_progs = (removals_programs if removals_programs is not None
                     else previous_doc.get("removals", {}).get("programs", ()))
        rem_mods = (removals_modules if removals_modules is not None
                    else previous_doc.get("removals", {}).get("modules"))
        new_doc = services.review_profile(
            inventory, selection, profile=prof, base=parent,
            removals_kde=rem_kde, removals_programs=rem_progs, removals_modules=rem_mods,
        )
    else:
        new_doc = services.review(inventory, selection)
    return new_doc, diff_presets(previous_doc, new_doc)


def format_diff(diff, *, title="Diferenças detectadas"):
    lines = [title]
    if not diff.items:
        lines.append("Nenhuma diferença entre as versões comparadas.")
    else:
        for item in diff.items:
            label = ALL_LABELS.get(item.key, item.key)
            if item.status == "adicionado":
                detail = f"+ {item.after}"
            elif item.status == "removido":
                detail = f"- {item.before}"
            else:
                detail = f"{item.before} -> {item.after}"
            lines.append(f"  [{item.section}] {label} ({item.status}): {detail}")
    if diff.warnings:
        lines.append("Avisos:")
        lines.extend(f"  - {w}" for w in diff.warnings)
    return "\n".join(lines)
