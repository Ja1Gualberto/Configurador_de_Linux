"""Esquemas fechados v1 e v2. Recursos autocontidos são dados, nunca destinos de escrita."""

import base64
from hashlib import sha256
import json

from .core import LABELS
from .images import decode
from .module_specs import FIELDS_BY_MODULE, MODULE_SPECS, validate_field
from .security import MAX_IMAGE, MAX_JSON, NAME, PROFILE, VERSION, Invalid, relative_json_path, text


def require(ok):
    if not ok:
        raise Invalid("Preset inválido ou fora da cobertura suportada.")


def keys(obj, fields):
    require(isinstance(obj, dict) and set(obj) == set(fields))


def image_type(data):
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    raise Invalid("Recurso do manifesto não reconhecido como PNG ou JPEG normalizado.")


def image_digests(modules):
    """Digests de imagens referenciados pelos módulos selecionados."""
    values = [modules.get("kde", {}).get("wallpaper")]
    values += [modules.get("login", {}).get(key) for key in ("screen", "lock_wallpaper")]
    return {value for value in values if value and value != "default"}


def _validate_environment(env):
    keys(env, ("distribution", "architecture", "desktop", "session", "plasma"))
    require(env["distribution"] in ("arch", "cachyos") and env["architecture"] == "x86_64"
            and env["desktop"] == "KDE" and env["session"] == "wayland")
    text(env["plasma"], r"6\.[0-9][A-Za-z0-9._+-]{0,63}")


def _validate_modules_and_resources(modules, assets, *, allow_extended=False):
    require(isinstance(modules, dict))
    if not allow_extended:
        keys(modules, ("kde",))
    else:
        require(set(modules) <= MODULE_SPECS.keys())
    prefs = modules.get("kde", {})
    require(isinstance(prefs, dict) and set(prefs) <= LABELS.keys())
    require(isinstance(assets, dict))
    wallpaper = prefs.get("wallpaper", "default")
    text(wallpaper, r"default|[0-9a-f]{64}")
    for key, value in prefs.items():
        if key != "wallpaper":
            validate_field("kde", key, value)
    has_any = bool(prefs)
    for mod_name, mod_values in modules.items():
        if mod_name == "kde":
            continue
        require(isinstance(mod_values, dict) and set(mod_values) <= FIELDS_BY_MODULE[mod_name].keys())
        for key, value in mod_values.items():
            validate_field(mod_name, key, value)
        if mod_values:
            has_any = True
    require(set(assets) == image_digests(modules))
    for digest, asset in assets.items():
        keys(asset, ("media_type", "base64"))
        encoded = asset["base64"]
        require(isinstance(encoded, str) and len(encoded) <= 4*((MAX_IMAGE+2)//3))
        try:
            data = base64.b64decode(encoded, validate=True)
        except ValueError:
            raise Invalid("Recurso com codificação inválida.") from None
        require(len(data) <= MAX_IMAGE and sha256(data).hexdigest() == digest
                and image_type(data) == asset["media_type"])
    return has_any, modules


def _validate_programs(programs):
    require(isinstance(programs, list) and len(programs) <= 20000)
    names = set()
    for item in programs:
        keys(item, ("name", "version", "origin", "repository"))
        name = text(item["name"], NAME)
        require(name not in names)
        names.add(name)
        text(item["version"], VERSION)
        require(item["origin"] in ("repository", "external", "unknown", "aur-user-confirmed"))
        if item["origin"] == "repository":
            text(item["repository"], NAME)
        else:
            require(item["repository"] is None)
    return names


def _validate_removals(removals, modules, program_names):
    require(isinstance(removals, dict) and {"kde", "programs"} <= removals.keys()
            and set(removals) <= {"kde", "programs", "modules"})
    kde_prefs = modules.get("kde", {})
    kde_removals = removals["kde"]
    prog_removals = removals["programs"]
    require(isinstance(kde_removals, list) and isinstance(prog_removals, list))
    seen_kde = set()
    for key in kde_removals:
        require(isinstance(key, str) and key in LABELS and key not in seen_kde and key not in kde_prefs)
        seen_kde.add(key)
    seen_progs = set()
    for name in prog_removals:
        text(name, NAME)
        require(name not in seen_progs and name not in program_names)
        seen_progs.add(name)
    seen_extra = False
    extra_removals = removals.get("modules")
    if extra_removals is not None:
        require(isinstance(extra_removals, dict) and set(extra_removals) <= set(FIELDS_BY_MODULE))
        for mod_name, keys_list in extra_removals.items():
            require(isinstance(keys_list, list))
            mod_defined = modules.get(mod_name, {})
            seen_mod = set()
            for key in keys_list:
                require(isinstance(key, str) and key in FIELDS_BY_MODULE[mod_name]
                        and key not in seen_mod and key not in mod_defined)
                seen_mod.add(key)
                seen_extra = True
    return bool(seen_kde or seen_progs or seen_extra)


def validate(doc):
    require(isinstance(doc, dict) and type(doc.get("schema_version")) is int)
    version = doc["schema_version"]
    if version == 1:
        keys(doc, ("schema_version", "environment", "modules", "programs", "resources"))
        _validate_environment(doc["environment"])
        has_mods, _ = _validate_modules_and_resources(doc["modules"], doc["resources"], allow_extended=False)
        _validate_programs(doc["programs"])
        require(bool(has_mods or doc["programs"]))
        return doc
    if version == 2:
        keys(doc, ("schema_version", "profile", "base", "environment", "modules", "programs", "resources", "removals"))
        text(doc["profile"], PROFILE)
        if doc["base"] is not None:
            relative_json_path(doc["base"])
        _validate_environment(doc["environment"])
        has_mods, modules = _validate_modules_and_resources(doc["modules"], doc["resources"], allow_extended=True)
        program_names = _validate_programs(doc["programs"])
        has_removals = _validate_removals(doc["removals"], modules, program_names)
        if doc["base"] is None:
            require(bool(has_mods or doc["programs"]) and not has_removals)
        else:
            require(bool(has_mods or doc["programs"] or has_removals))
        return doc
    raise Invalid("Versão de esquema do preset não suportada.")


def parse(data):
    require(len(data) <= MAX_JSON)

    def unique(pairs):
        obj = dict(pairs)
        require(len(obj) == len(pairs))
        return obj

    try:
        doc = validate(json.loads(data.decode("utf-8"), object_pairs_hook=unique))
        for asset in doc["resources"].values():
            decode(base64.b64decode(asset["base64"]), thumbnail=True)
        return doc
    except (ValueError, RecursionError) as error:
        raise Invalid("JSON inválido ou incompatível com o esquema do preset.") from error
