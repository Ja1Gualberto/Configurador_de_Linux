"""Planejar, executar e recuperar preferências sem depender da interface."""

import base64
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from hashlib import sha256
from secrets import token_hex

from . import profiles
from .images import clean_png
from .kde_apply import GLOBALS, Wallpaper
from .local_state import File, pack, unpack
from .module_adapters import MANAGED_FILES
from .presets import validate
from .security import Invalid


@dataclass(frozen=True)
class Change:
    key: str
    current: str
    desired: str
    status: str
    detail: str = ""


@dataclass(frozen=True)
class Plan:
    identity: dict
    items: tuple[Change, ...]
    global_file: File | None
    wallpaper: Wallpaper | None
    plasma_file: File | None
    image: bytes | None
    warnings: tuple[str, ...]
    extended_files: dict[str, File | None] = field(default_factory=dict)


@dataclass(frozen=True)
class Report:
    items: tuple[Change, ...]
    backup: str | None = None
    warning: str = ""


def stamp(file):
    return file.stamp() if file is not None else None


def show_wall(wall):
    return "Padrão do Plasma" if not wall.image else "Imagem local da sessão"


def plan(destination, preset, selected):
    validate(preset)
    prefs = profiles.flatten_modules(preset)
    selected = frozenset(selected)
    if not selected <= prefs.keys():
        raise Invalid("Seleção não pertence ao preset.")
    identity = destination.identity()
    qt = destination.qt()
    globals_file = wall = plasma_file = image = None
    extended_files = {}
    items = {}
    warnings = []
    if preset["environment"]["distribution"] != identity["distribution"]:
        warnings.append("Distribuição diferente da origem; recursos locais são conferidos no destino.")
    if preset["environment"]["plasma"] != identity["plasma"]:
        warnings.append("Versão do Plasma diferente da origem; reabra aplicativos para ver as mudanças.")
    if preset["programs"]:
        warnings.append(f"{len(preset['programs'])} programa(s) não selecionado(s) neste fluxo de preferências.")
    requested = {k: prefs[k] for k in sorted(GLOBALS & selected)}
    if requested:
        try:
            globals_file = destination.globals()
            actual, problems = destination.sections(requested, qt)
        except (OSError, Invalid):
            actual, problems = {}, dict.fromkeys(requested, "Configuração local inacessível ou insegura.")
        for key, value in requested.items():
            current = actual.get(key, "")
            problem = problems.get(key, "")
            status = "bloqueado" if problem else "já conforme" if current == value else "decisão"
            items[key] = Change(key, current, value, status, problem)
    if "wallpaper" in selected:
        value = prefs["wallpaper"]
        label = "Padrão do Plasma" if value == "default" else "Imagem incluída no preset"
        try:
            wall, plasma_file = destination.wallpaper(qt), destination.plasma_file()
            same = not wall.image
            if value != "default":
                image = clean_png(base64.b64decode(preset["resources"][value]["base64"]))
                same = wall.digest in (value, sha256(image).hexdigest())
            items["wallpaper"] = Change("wallpaper", show_wall(wall), label, "já conforme" if same else "decisão")
        except (OSError, Invalid):
            items["wallpaper"] = Change("wallpaper", "", label, "bloqueado",
                                        "Imagem, plugin, número de telas ou configuração do Plasma não suportados.")
    extended_req = {k: prefs[k] for k in sorted(selected - GLOBALS - {"wallpaper"})}
    if extended_req:
        try:
            actual, problems = destination.read_extended_values(extended_req)
        except (OSError, Invalid):
            actual, problems = {}, dict.fromkeys(extended_req, "Módulo local inacessível ou inseguro.")
        for item_id, value in extended_req.items():
            current = actual.get(item_id, "")
            problem = problems.get(item_id, "")
            if not problem and current != value:
                rel = destination.extended_file_for(item_id)
                if rel and rel not in extended_files:
                    try:
                        extended_files[rel] = (
                            globals_file if rel == "kdeglobals" and globals_file is not None
                            else destination.read_extended_file(rel)
                        )
                    except (OSError, Invalid):
                        problem = f"Arquivo {rel} inacessível ou inseguro."
            status = "bloqueado" if problem else "já conforme" if current == value else "decisão"
            items[item_id] = Change(item_id, current, value, status, problem)
    for key in prefs.keys() - selected:
        items[key] = Change(key, "", "", "ignorado", "Preferência não selecionada.")
    return Plan(identity, tuple(items[k] for k in prefs), globals_file, wall, plasma_file,
                image, tuple(warnings), extended_files)


def acted(item, status, detail=""):
    return Change(item.key, item.current, item.desired, status, detail)


def choices(items, approved):
    approved = frozenset(approved)
    if not approved <= {item.key for item in items if item.status == "decisão"}:
        raise Invalid("Somente mudanças pendentes na prévia podem ser autorizadas.")
    results = {item.key: (acted(item, "ignorado", "Preferência existente preservada.")
                          if item.status == "decisão" else item) for item in items}
    return approved, results


def journal(identity):
    return {"version": 1, "identity": identity, "created": datetime.now(timezone.utc).isoformat(), "entries": {}}


def entry(before, **details):
    return {"before": pack(before), "finished": False, **details}


def _record(store, data):
    identifier = token_hex(16)
    store.save(identifier, data, create=True)
    return identifier


def execute(destination, preview, approved):
    approved, results = choices(preview.items, approved)
    if not approved:
        return Report(tuple(results.values()))
    store = destination.backups
    data = journal(preview.identity)
    requested = {item.key: item.desired for item in preview.items if item.key in approved & GLOBALS}
    requested_ext = {
        item.key: item.desired for item in preview.items
        if item.key in approved and item.key not in GLOBALS and item.key != "wallpaper"
    }
    identifier = None
    warning = ""
    try:
        with store.lock():
            if destination.identity() != preview.identity:
                raise Invalid("O destino mudou; gere uma nova prévia.")
            qt = destination.qt()
            entries = data["entries"]
            if requested:
                current, problems = destination.sections(requested, qt)
                old_values = {item.key: item.current for item in preview.items if item.key in requested}
                if problems or current != old_values or destination.globals() != preview.global_file:
                    raise Invalid("Configuração ou dependência mudou; gere nova prévia.")
                entries["kdeglobals"] = entry(preview.global_file)
            if "wallpaper" in approved:
                if destination.wallpaper(qt) != preview.wallpaper or destination.plasma_file() != preview.plasma_file:
                    raise Invalid("Papel de parede mudou; gere nova prévia.")
                entries["wallpaper"] = entry(preview.plasma_file, wall_before=asdict(preview.wallpaper))
            ext_groups = {}
            if requested_ext:
                current, problems = destination.read_extended_values(requested_ext)
                old_values = {item.key: item.current for item in preview.items if item.key in requested_ext}
                if problems or current != old_values:
                    raise Invalid("Configuração ou dependência mudou; gere nova prévia.")
                for item_id, wanted in requested_ext.items():
                    rel = destination.extended_file_for(item_id)
                    if not rel:
                        raise Invalid("Item selecionado não suporta gravação automática.")
                    ext_groups.setdefault(rel, {})[item_id] = wanted
                for rel in ext_groups:
                    expected_file = preview.extended_files.get(rel)
                    live_file = destination.globals() if rel == "kdeglobals" else destination.read_extended_file(rel)
                    if live_file != expected_file:
                        raise Invalid(f"Arquivo {rel} mudou; gere nova prévia.")
                    if rel not in entries:
                        entries[rel] = entry(expected_file)
            identifier = _record(store, data)
            if requested:
                saved = entries["kdeglobals"]
                try:
                    applied = destination.write_globals(preview.global_file, requested)
                    if applied != destination.globals():
                        raise Invalid("O arquivo mudou após a gravação.")
                except (OSError, Invalid):
                    # Estado desconhecido: não usar uma gravação externa como resultado da operação.
                    for key in requested:
                        results[key] = acted(results[key], "falhou", "Arquivo não confirmado; backup disponível.")
                else:
                    saved.update(finished=True, after=stamp(applied))
                    store.save(identifier, data)
                    try:
                        current, _ = destination.sections(requested, destination.qt())
                    except (Invalid, OSError):
                        current = {}
                    for key, wanted in requested.items():
                        ok = current.get(key) == wanted
                        results[key] = acted(results[key], "concluído" if ok else "falhou",
                                             "Verificado em nova consulta." if ok else "Valor efetivo não confirmado.")
            if "wallpaper" in approved:
                saved = entries["wallpaper"]
                old = preview.wallpaper
                try:
                    digest = sha256(preview.image).hexdigest() if preview.image else None
                    uri = "" if digest is None else destination.install_image(digest, preview.image)
                    destination.set_wallpaper(old, preview.plasma_file, uri, digest)
                    now = destination.wallpaper(destination.qt())
                    if (now.image, now.digest) != (uri, digest):
                        raise Invalid("Papel de parede não confirmado.")
                except (OSError, Invalid):
                    results["wallpaper"] = acted(results["wallpaper"], "falhou",
                                                 "Estado não confirmado; backup disponível.")
                else:
                    saved.update(finished=True, wall_after=asdict(now))
                    store.save(identifier, data)
                    results["wallpaper"] = acted(results["wallpaper"], "concluído", "Confirmado pelo Plasma.")
            for rel, group_items in ext_groups.items():
                saved = entries[rel]
                before_file = (destination.globals() if rel == "kdeglobals" and requested
                               else preview.extended_files[rel])
                try:
                    applied = destination.write_extended_file(rel, before_file, group_items)
                    live = destination.globals() if rel == "kdeglobals" else destination.read_extended_file(rel)
                    if applied != live:
                        raise Invalid("O arquivo mudou após a gravação.")
                except (OSError, Invalid):
                    for key in group_items:
                        results[key] = acted(results[key], "falhou", "Arquivo não confirmado; backup disponível.")
                else:
                    saved.update(finished=True, after=stamp(applied))
                    store.save(identifier, data)
                    try:
                        current, _ = destination.read_extended_values(group_items)
                    except (Invalid, OSError):
                        current = {}
                    for key, wanted in group_items.items():
                        ok = current.get(key) == wanted
                        results[key] = acted(results[key], "concluído" if ok else "falhou",
                                             "Verificado em nova consulta." if ok else "Valor efetivo não confirmado.")
    except (OSError, Invalid) as error:
        warning = (str(error) if isinstance(error, Invalid) else
                   "Não foi possível ler, bloquear ou gravar arquivos locais.")
        for key in approved:
            if results[key].status == "ignorado":
                results[key] = acted(results[key], "bloqueado" if identifier is None else "falhou", warning)
    return Report(tuple(results.values()), str(store.path(identifier)) if identifier else None, warning)


@dataclass(frozen=True)
class Recovery:
    identifier: str
    items: tuple[Change, ...]
    conflicts: frozenset
    file: File | None
    wallpaper: Wallpaper | None
    plasma: File | None
    journal: dict
    extended_files: dict[str, File | None] = field(default_factory=dict)


def recovery(destination, identifier):
    data = destination.backups.get(identifier)
    allowed = {"kdeglobals", "wallpaper"} | MANAGED_FILES
    if (not isinstance(data, dict) or data.get("version") != 1
            or data.get("identity") != destination.identity() or not isinstance(data.get("entries"), dict)
            or not data["entries"] or data["entries"].keys() - allowed):
        raise Invalid("Backup inválido, de outro destino ou de outra versão do Plasma.")
    file = wall = plasma = None
    extended_files = {}
    items = []
    conflicts = set()
    for key, values in data["entries"].items():
        if not isinstance(values, dict) or "before" not in values or type(values.get("finished")) is not bool:
            raise Invalid("Registro de backup inválido.")
        initial = unpack(values["before"])
        if key == "kdeglobals":
            file = destination.globals()
            same, conflict = initial == file, not values["finished"] or stamp(file) != values.get("after")
        elif key == "wallpaper":
            try:
                wall, plasma = destination.wallpaper(destination.qt()), destination.plasma_file()
                old = Wallpaper(**values["wall_before"])
                same = (old.image, old.digest) == (wall.image, wall.digest)
                if destination.image_digest(old.image) != old.digest:
                    raise Invalid("Imagem original ausente ou alterada.")
                conflict = not values["finished"] or values.get("wall_after") != asdict(wall)
            except (OSError, Invalid, KeyError, TypeError, ValueError):
                items.append(Change(key, "", "", "bloqueado", "Papel de parede incompatível com a restauração."))
                continue
        else:
            ext_file = destination.read_extended_file(key)
            extended_files[key] = ext_file
            same, conflict = initial == ext_file, not values["finished"] or stamp(ext_file) != values.get("after")
        if not same and conflict:
            conflicts.add(key)
        items.append(Change(key, "Estado atual", "Estado salvo no backup", "já conforme" if same else "decisão",
                            "Houve mudança posterior ou a execução foi interrompida."
                            if not same and conflict else ""))
    return Recovery(identifier, tuple(items), frozenset(conflicts), file, wall, plasma, data, extended_files)


def restore(destination, preview, approved, replace_conflicts=False):
    approved, results = choices(preview.items, approved)
    if not approved:
        return Report(tuple(results.values()))
    store = destination.backups
    identifier = None
    warning = ""
    try:
        with store.lock():
            if approved & preview.conflicts and not replace_conflicts:
                raise Invalid("Confirme separadamente a substituição de alterações posteriores.")
            if recovery(destination, preview.identifier) != preview:
                raise Invalid("Estado mudou; gere uma nova prévia de restauração.")
            # O estado substituído pela restauração também deve poder ser recuperado.
            undo = journal(preview.journal["identity"])
            for key in approved:
                if key == "kdeglobals":
                    undo["entries"]["kdeglobals"] = entry(preview.file)
                elif key == "wallpaper":
                    undo["entries"]["wallpaper"] = entry(preview.plasma, wall_before=asdict(preview.wallpaper))
                else:
                    undo["entries"][key] = entry(preview.extended_files[key])
            identifier = _record(store, undo)
            originals = preview.journal["entries"]
            for key in sorted(approved):
                record = undo["entries"][key]
                try:
                    if key == "kdeglobals":
                        before = unpack(originals[key]["before"])
                        destination.restore_globals(preview.file, before)
                        now = destination.globals()
                        if now != before:
                            raise Invalid("Restauração do arquivo não verificada.")
                        record.update(finished=True, after=stamp(now))
                    elif key == "wallpaper":
                        old = Wallpaper(**originals[key]["wall_before"])
                        destination.set_wallpaper(preview.wallpaper, preview.plasma, old.image, old.digest)
                        now = destination.wallpaper(destination.qt())
                        if (now.image, now.digest) != (old.image, old.digest):
                            raise Invalid("Restauração do papel de parede não verificada.")
                        record.update(finished=True, wall_after=asdict(now))
                    else:
                        before = unpack(originals[key]["before"])
                        destination.restore_extended_file(key, preview.extended_files[key], before)
                        now = destination.read_extended_file(key)
                        if now != before:
                            raise Invalid("Restauração do arquivo não verificada.")
                        record.update(finished=True, after=stamp(now))
                    store.save(identifier, undo)
                    results[key] = acted(results[key], "concluído", "Restauração verificada.")
                except (OSError, Invalid):
                    results[key] = acted(results[key], "falhou", "Não foi possível confirmar a restauração.")
    except (OSError, Invalid) as error:
        warning = str(error) if isinstance(error, Invalid) else "Não foi possível proteger o backup local."
        for key in approved:
            if results[key].status == "ignorado":
                results[key] = acted(results[key], "bloqueado" if identifier is None else "falhou", warning)
    return Report(tuple(results.values()), str(store.path(identifier)) if identifier else None, warning)
