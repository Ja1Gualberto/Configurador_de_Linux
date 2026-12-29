"""Aceitação das áreas de sessão em VM descartável, nunca no host.

Exige pipewire-pulse; com mais de uma tela, o papel de parede é conferido em todas.
  python acceptance.py session <diretório novo>   painéis, widgets, regras, telas, áudio e imagens
  python acceptance.py login <diretório novo>     tela de login (pacote nativo e senha no agente KDE)
"""

import argparse
import base64
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys

from PySide6.QtGui import QColor, QImage

from configurador_linux import application, profiles, storage, structured
from configurador_linux.images import clean_image
from configurador_linux.kde_apply import Destination


def cli(*args, check=True):
    result = subprocess.run([sys.executable, "-m", "configurador_linux", *map(str, args)],
                            stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=600)
    if check:
        assert result.returncode == 0, f"{args}: {result.stdout}{result.stderr}"
    return result.stdout + result.stderr


def make_image(work, color):
    image = QImage(640, 480, QImage.Format.Format_RGB32)
    image.fill(QColor(color))
    path = work / "origem.png"
    assert image.save(str(path))
    data, media_type = clean_image(path.read_bytes())
    digest = sha256(data).hexdigest()
    return digest, {digest: {"media_type": media_type, "base64": base64.b64encode(data).decode()}}


def build(dest, work, values, resources):
    preset = {"schema_version": 2, "profile": "prova", "base": None,
              "environment": {k: dest.identity()[k] for k in
                              ("distribution", "architecture", "desktop", "session", "plasma")},
              "modules": profiles.unflatten_modules(values), "programs": [], "resources": resources,
              "removals": {"kde": [], "programs": []}}
    path = work / "preset.json"
    storage.export(path, preset)
    return path, preset


def report(dest, preset, label):
    plan = application.plan(dest, preset, profiles.flatten_modules(preset))
    for item in plan.items:
        line = f"{label} {item.key}: {item.status} {item.detail}"
        if item.status != "já conforme":
            line += f"\n    atual:     {item.current[:600]}\n    pretendido: {item.desired[:600]}"
        print(line, flush=True)
    return {item.key: item.status for item in plan.items}


def round_trip(dest, work, path, preset, keys):
    """Aplicar pelo terminal, conferir, reaplicar e restaurar."""
    before = set(dest.backups.list())
    states = {key: dest.live(key).snapshot() for key in keys if key != "wallpaper"}
    walls = dest.wallpaper(dest.qt()).screens() if "wallpaper" in keys else None
    print(cli("apply", path, "--all-prefs", "--yes"), flush=True)
    created = set(dest.backups.list()) - before
    assert len(created) == 1, "a aplicação não gerou backup (item bloqueado?)"
    identifier, = created
    after = report(dest, preset, "depois de aplicar")
    if walls is not None:
        screens = dest.wallpaper(dest.qt()).screens()
        print(f"telas: {len(screens)}, imagens distintas: {len(set(screens))}")
    assert set(after.values()) == {"já conforme"}, after
    again = cli("apply", path, "--all-prefs", "--yes")
    assert "Nenhuma mudança pendente" in again, again[-900:]
    print(cli("restore", identifier, "--replace-conflicts", "--yes"), flush=True)
    different = [key for key, state in states.items() if dest.live(key).snapshot() != state]
    if walls is not None and dest.wallpaper(dest.qt()).screens() != walls:
        different.append("wallpaper")
    for key in different:
        if key != "wallpaper":
            print(f"DIFERE {key}\n    antes: {states[key]}\n    agora: {dest.live(key).snapshot()}")
    assert not different, different
    print("restauração conferida")


def session(dest, work):
    panels = json.loads(dest.live("shell:panels").capture())
    panels.append({"screen": 0, "location": "top", "height": 36, "alignment": "center", "lengthMode": "fill",
                   "floating": False, "hiding": "none", "widgets": [
                       {"type": "org.kde.plasma.kickoff", "settings": {}},
                       {"type": "org.kde.plasma.icontasks",
                        "settings": {"launchers": "applications:org.kde.konsole.desktop"}},
                       {"type": "org.kde.plasma.digitalclock", "settings": {"showDate": "false"}}]})
    layout = json.loads(dest.live("display:layout").capture())
    first = next(o for o in layout if o["name"] == "Virtual-1")
    outputs = json.loads(subprocess.run(["kscreen-doctor", "-j"], capture_output=True, text=True).stdout)["outputs"]
    offered = [f"{m['name'].split('@')[0]}@{round(float(m['name'].split('@')[1]))}"
               for o in outputs if o["name"] == "Virtual-1" for m in o["modes"]]
    first["mode"] = next(m for m in ("1280x720@60", "1024x768@60", "800x600@60", *offered)
                         if m in offered and m != first["mode"])
    subprocess.run(["pactl", "load-module", "module-null-sink", "sink_name=prova"], check=True,
                   stdout=subprocess.DEVNULL)
    subprocess.run(["pactl", "set-default-sink", "prova"], check=True)
    sink = "prova"
    subprocess.run(["pactl", "set-sink-volume", sink, "100%"], check=True)
    subprocess.run(["pactl", "set-sink-mute", sink, "0"], check=True)
    digest, resources = make_image(work, "#2255aa")
    values = {
        "shell:panels": structured.encode(panels),
        "shell:desktop_widgets": structured.encode(
            [{"type": "org.kde.plasma.analogclock", "x": 64, "y": 64, "width": 256, "height": 256}]),
        "windows:rules": structured.encode([{"id": "prova-etapa5", "settings": {
            "Description": "Prova", "wmclass": "konsole", "wmclassmatch": "1", "above": "true",
            "aboverule": "2"}}]),
        "display:layout": structured.encode(layout),
        "audio:output": structured.encode({"device": sink, "volume": 55, "muted": True}),
        "login:lock_wallpaper": digest,
        "wallpaper": digest,
    }
    failures = []
    for key, value in values.items():
        folder = work / key.replace(":", "_")
        folder.mkdir()
        used = resources if value == digest else {}
        path, preset = build(dest, folder, {key: value}, used)
        print(f"===== {key}", flush=True)
        try:
            round_trip(dest, folder, path, preset, [key])
        except AssertionError as error:
            failures.append(key)
            print(f"FALHOU {key}: {str(error)[:900]}", flush=True)
    captured = work / "captured.json"
    print(cli("capture", "-o", captured, "--all-prefs", "--personal-images", "--yes")[:300])
    found = sorted(profiles.flatten_modules(storage.load(captured)))
    print("capturados:", [k for k in found if k in values or k.startswith(("audio", "login"))])
    print("FALHAS:", failures or "nenhuma")


def login(dest, work):
    digest, resources = make_image(work, "#883366")
    path, preset = build(dest, work, {"login:screen": digest}, resources)
    config = Path("/etc/plasmalogin.conf")
    before = config.read_bytes() if config.exists() else None
    round_trip(dest, work, path, preset, ["login:screen"])
    after = config.read_bytes() if config.exists() else None
    print("arquivo de login idêntico ao original:", before == after)
    assert before == after


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("phase", choices=("session", "login"))
    parser.add_argument("workspace", type=Path)
    args = parser.parse_args()
    assert os.geteuid() != 0
    args.workspace.mkdir(mode=0o700)
    {"session": session, "login": login}[args.phase](Destination(), args.workspace)


if __name__ == "__main__":
    main()
