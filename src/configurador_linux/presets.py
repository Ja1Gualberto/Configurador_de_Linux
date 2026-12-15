"""Esquemas fechados v1 e v2. Recursos autocontidos são dados, nunca destinos de escrita."""

import base64
from hashlib import sha256
import json

from .core import LABELS
from .images import decode
from .security import FONT, MAX_IMAGE, MAX_JSON, NAME, PROFILE, THEME, VERSION, Invalid, relative_json_path, text


def require(ok):
    if not ok:
        raise Invalid("Preset inválido ou fora da cobertura suportada.")


def keys(obj, fields):
    require(isinstance(obj, dict) and set(obj) == set(fields))


def image_type(data):
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    raise Invalid("Recurso do manifesto não reconhecido como PNG normalizado.")


def _validate_environment(env):
    keys(env, ("distribution", "architecture", "desktop", "session", "plasma"))
    require(env["distribution"] in ("arch", "cachyos") and env["architecture"] == "x86_64"
            and env["desktop"] == "KDE" and env["session"] == "wayland")
    text(env["plasma"], r"6\.[0-9][A-Za-z0-9._+-]{0,63}")


def _validate_modules_and_resources(modules, assets):
    keys(modules, ("kde",))
    prefs = modules["kde"]
    require(isinstance(prefs, dict) and set(prefs) <= LABELS.keys())
    require(isinstance(assets, dict))
    wallpaper = prefs.get("wallpaper", "default")
    text(wallpaper, r"default|[0-9a-f]{64}")
    require(set(assets) == (set() if wallpaper == "default" else {wallpaper}))
    for key, value in prefs.items():
        if key != "wallpaper":
            text(value, FONT if key == "font" else THEME)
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
    return prefs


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


def _validate_removals(removals, prefs, program_names):
    keys(removals, ("kde", "programs"))
    kde_removals = removals["kde"]
    prog_removals = removals["programs"]
    require(isinstance(kde_removals, list) and isinstance(prog_removals, list))
    seen_kde = set()
    for key in kde_removals:
        require(isinstance(key, str) and key in LABELS and key not in seen_kde and key not in prefs)
        seen_kde.add(key)
    seen_progs = set()
    for name in prog_removals:
        text(name, NAME)
        require(name not in seen_progs and name not in program_names)
        seen_progs.add(name)
    return seen_kde, seen_progs


def validate(doc):
    require(isinstance(doc, dict) and type(doc.get("schema_version")) is int)
    version = doc["schema_version"]
    if version == 1:
        keys(doc, ("schema_version", "environment", "modules", "programs", "resources"))
        _validate_environment(doc["environment"])
        prefs = _validate_modules_and_resources(doc["modules"], doc["resources"])
        _validate_programs(doc["programs"])
        require(bool(prefs or doc["programs"]))
        return doc
    if version == 2:
        keys(doc, ("schema_version", "profile", "base", "environment", "modules", "programs", "resources", "removals"))
        text(doc["profile"], PROFILE)
        if doc["base"] is not None:
            relative_json_path(doc["base"])
        _validate_environment(doc["environment"])
        prefs = _validate_modules_and_resources(doc["modules"], doc["resources"])
        program_names = _validate_programs(doc["programs"])
        seen_kde, seen_progs = _validate_removals(doc["removals"], prefs, program_names)
        if doc["base"] is None:
            require(bool(prefs or doc["programs"]) and not seen_kde and not seen_progs)
        else:
            require(bool(prefs or doc["programs"] or seen_kde or seen_progs))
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
