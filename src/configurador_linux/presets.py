"""Esquema fechado v1. Recursos autocontidos são dados, nunca destinos de escrita."""

import base64
from hashlib import sha256
import json

from .core import LABELS
from .images import decode
from .security import FONT, MAX_IMAGE, MAX_JSON, NAME, THEME, VERSION, Invalid, text


def require(ok):
    if not ok:
        raise Invalid("Preset inválido ou fora da cobertura da versão 1.")


def keys(obj, fields):
    require(isinstance(obj, dict) and set(obj) == set(fields))


def image_type(data):
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    raise Invalid("Recurso do manifesto não reconhecido como PNG normalizado.")


def validate(doc):
    keys(doc, ("schema_version", "environment", "modules", "programs", "resources"))
    require(type(doc["schema_version"]) is int and doc["schema_version"] == 1)
    env = doc["environment"]
    keys(env, ("distribution", "architecture", "desktop", "session", "plasma"))
    require(env["distribution"] in ("arch", "cachyos") and env["architecture"] == "x86_64"
            and env["desktop"] == "KDE" and env["session"] == "wayland")
    text(env["plasma"], r"6\.[0-9][A-Za-z0-9._+-]{0,63}")
    keys(doc["modules"], ("kde",))
    prefs = doc["modules"]["kde"]
    require(isinstance(prefs, dict) and set(prefs) <= LABELS.keys())
    assets = doc["resources"]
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
    programs = doc["programs"]
    require(isinstance(programs, list) and len(programs) <= 20000 and (prefs or programs))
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
    return doc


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
        raise Invalid("JSON inválido ou incompatível com o esquema 1.") from error
