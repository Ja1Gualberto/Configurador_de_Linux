"""Planejar, executar e recuperar preferências sem depender da interface."""

import base64
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from hashlib import sha256
import json
from secrets import token_hex

from . import profiles
from .images import clean_image
from .kde_apply import GLOBALS, Wallpaper
from .local_state import File, pack, unpack
from .live import ADAPTERS as LIVE, IMAGE_ITEMS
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
    live_states: dict = field(default_factory=dict)
    images: dict[str, bytes] = field(default_factory=dict)


@dataclass(frozen=True)
class Report:
    items: tuple[Change, ...]
    backup: str | None = None
    warning: str = ""


def stamp(file):
    return file.stamp() if file is not None else None


LIVE_NOTICES = {
    "shell:panels": "Substitui todos os painéis; ajustes de widgets fora da lista voltam ao padrão.",
    "shell:desktop_widgets": "Substitui os widgets da área de trabalho da primeira tela.",
    "display:layout": "Pode deixar uma tela sem imagem; a restauração está no backup.",
    "login:screen": "Pede senha de administrador e altera /etc/plasmalogin.conf.",
}


def live_order(key):
    # Telas, depois painéis (que mudam a área útil) e só então o restante.
    first = ("display:layout", "shell:panels")
    return (first.index(key) if key in first else len(first), key)


def fingerprint(state):
    return sha256(json.dumps(state, sort_keys=True).encode()).hexdigest()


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
                image = clean_image(base64.b64decode(preset["resources"][value]["base64"]))[0]
                same = all(digest in (value, sha256(image).hexdigest()) for _, digest in wall.screens())
            else:
                same = not any(item for item, _ in wall.screens())
            items["wallpaper"] = Change("wallpaper", show_wall(wall), label, "já conforme" if same else "decisão")
        except (OSError, Invalid):
            items["wallpaper"] = Change("wallpaper", "", label, "bloqueado",
                                        "Imagem, plugin, número de telas ou configuração do Plasma não suportados.")
    live_states, images = {}, {}
    for item_id in sorted(selected & LIVE.keys()):
        value, note = prefs[item_id], ""
        try:
            adapter = destination.live(item_id)
            value, note = adapter.adapt(value)
            current, problem = adapter.read(value)
            if not problem and current != value:
                live_states[item_id] = adapter.snapshot()
                if item_id in IMAGE_ITEMS and value != "default":
                    images[value] = base64.b64decode(preset["resources"][value]["base64"])
        except (OSError, Invalid, ValueError, KeyError, TypeError):
            current, problem = "", "Serviço ausente ou estado local não verificável."
        status = "bloqueado" if problem else "já conforme" if current == value else "decisão"
        items[item_id] = Change(item_id, current, value, status,
                                problem or (" ".join(filter(None, (note, LIVE_NOTICES.get(item_id, ""))))
                                            if status == "decisão" else note))
    extended_req = {k: prefs[k] for k in sorted(selected - GLOBALS - {"wallpaper"} - LIVE.keys())}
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
                image, tuple(warnings), extended_files, live_states, images)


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
        if item.key in approved and item.key not in GLOBALS and item.key != "wallpaper" and item.key not in LIVE
    }
    requested_live = {item.key: item.desired for item in preview.items if item.key in approved & LIVE.keys()}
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
            old_live = {item.key: item.current for item in preview.items if item.key in requested_live}
            for item_id, wanted in requested_live.items():
                adapter = destination.live(item_id)
                current, problem = adapter.read(wanted)
                if problem or current != old_live[item_id] or adapter.snapshot() != preview.live_states[item_id]:
                    raise Invalid("Estado da sessão mudou; gere nova prévia.")
                entries[item_id] = entry(None, state=preview.live_states[item_id])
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
                    if any(screen != (uri, digest) for screen in now.screens()):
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
            # Telas primeiro: painéis dependem da disposição dos monitores.
            for item_id in sorted(requested_live, key=live_order):
                wanted = requested_live[item_id]
                adapter = destination.live(item_id)
                try:
                    adapter.apply(wanted, preview.images)
                    after = adapter.snapshot()
                    current, _ = adapter.read(wanted)
                except (OSError, Invalid, ValueError, KeyError, TypeError) as error:
                    detail = str(error) if isinstance(error, Invalid) else "Estado não confirmado."
                    results[item_id] = acted(results[item_id], "falhou", detail + " Backup disponível.")
                    continue
                entries[item_id].update(finished=True, after=fingerprint(after))
                store.save(identifier, data)
                ok = current == wanted
                results[item_id] = acted(results[item_id], "concluído" if ok else "falhou",
                                         "Verificado em nova consulta." if ok else "Valor efetivo não confirmado.")
            # Serviços acionados acima podem regravar arquivos já publicados nesta execução.
            if requested_live:
                for key, saved in entries.items():
                    if key not in LIVE and key != "wallpaper" and saved["finished"]:
                        file = destination.globals() if key == "kdeglobals" else destination.read_extended_file(key)
                        saved["after"] = stamp(file)
                store.save(identifier, data)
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
    live_states: dict = field(default_factory=dict)


def recovery(destination, identifier):
    data = destination.backups.get(identifier)
    allowed = {"kdeglobals", "wallpaper"} | MANAGED_FILES | LIVE.keys()
    if (not isinstance(data, dict) or data.get("version") != 1
            or data.get("identity") != destination.identity() or not isinstance(data.get("entries"), dict)
            or not data["entries"] or data["entries"].keys() - allowed):
        raise Invalid("Backup inválido, de outro destino ou de outra versão do Plasma.")
    file = wall = plasma = None
    extended_files = {}
    live_states = {}
    items = []
    conflicts = set()
    for key, values in data["entries"].items():
        if not isinstance(values, dict) or "before" not in values or type(values.get("finished")) is not bool:
            raise Invalid("Registro de backup inválido.")
        initial = unpack(values["before"])
        if key in LIVE:
            try:
                live_states[key] = now = destination.live(key).snapshot()
                same = now == values["state"]
                conflict = not values["finished"] or values.get("after") != fingerprint(now)
            except (OSError, Invalid, ValueError, KeyError, TypeError):
                items.append(Change(key, "", "", "bloqueado", "Serviço indisponível para a restauração."))
                continue
        elif key == "kdeglobals":
            file = destination.globals()
            same, conflict = initial == file, not values["finished"] or stamp(file) != values.get("after")
        elif key == "wallpaper":
            try:
                wall, plasma = destination.wallpaper(destination.qt()), destination.plasma_file()
                old = Wallpaper(**values["wall_before"])
                same = old.screens() == wall.screens()
                if any(destination.image_digest(image) != digest for image, digest in old.screens()):
                    raise Invalid("Imagem original ausente ou alterada.")
                saved_after = values.get("wall_after")
                conflict = not values["finished"] or saved_after is None or Wallpaper(**saved_after) != wall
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
    return Recovery(identifier, tuple(items), frozenset(conflicts), file, wall, plasma, data,
                    extended_files, live_states)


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
                elif key in LIVE:
                    undo["entries"][key] = entry(None, state=preview.live_states[key])
                else:
                    undo["entries"][key] = entry(preview.extended_files[key])
            identifier = _record(store, undo)
            originals = preview.journal["entries"]
            # Arquivos e papel de parede antes das áreas da sessão; telas antes dos painéis.
            for key in sorted(approved, key=lambda k: (k in LIVE, live_order(k))):
                record = undo["entries"][key]
                try:
                    if key in LIVE:
                        adapter = destination.live(key)
                        adapter.restore(originals[key]["state"])
                        now = adapter.snapshot()
                        if now != originals[key]["state"]:
                            raise Invalid("Restauração da sessão não verificada.")
                        record.update(finished=True, after=fingerprint(now))
                    elif key == "kdeglobals":
                        before = unpack(originals[key]["before"])
                        destination.restore_globals(preview.file, before)
                        now = destination.globals()
                        if now != before:
                            raise Invalid("Restauração do arquivo não verificada.")
                        record.update(finished=True, after=stamp(now))
                    elif key == "wallpaper":
                        old = Wallpaper(**originals[key]["wall_before"])
                        if old.others:
                            destination.set_wallpaper(preview.wallpaper, preview.plasma, old.image, old.digest,
                                                      old.others)
                        else:
                            destination.set_wallpaper(preview.wallpaper, preview.plasma, old.image, old.digest)
                        now = destination.wallpaper(destination.qt())
                        if now.screens() != old.screens():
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
                except (OSError, Invalid, ValueError, KeyError, TypeError):
                    results[key] = acted(results[key], "falhou", "Não foi possível confirmar a restauração.")
    except (OSError, Invalid) as error:
        warning = str(error) if isinstance(error, Invalid) else "Não foi possível proteger o backup local."
        for key in approved:
            if results[key].status == "ignorado":
                results[key] = acted(results[key], "bloqueado" if identifier is None else "falhou", warning)
    return Report(tuple(results.values()), str(store.path(identifier)) if identifier else None, warning)
