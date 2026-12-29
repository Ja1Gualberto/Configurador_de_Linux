"""Aceitação da etapa 5 em VM descartável com Plasma Wayland, nunca no host.

Exige dolphin, kate e konsole no convidado.
1. `python acceptance.py apply <diretório novo>`
2. Reiniciar o convidado e abrir a sessão.
3. `python acceptance.py verify <mesmo diretório>`
"""

import argparse
import json
import os
from pathlib import Path
import subprocess
import sys

from configurador_linux import application, profiles, storage
from configurador_linux.kde_apply import Destination
from configurador_linux.module_adapters import MANAGED_FILES
from configurador_linux.module_specs import FIELD_LIST

VALUES = {
    **{f"dolphin:{spec.key}": "true" for spec in FIELD_LIST if spec.module == "dolphin"},
    "default_apps:file_manager": "org.kde.dolphin.desktop",
    "default_apps:text_editor": "org.kde.kate.desktop",
    "default_apps:terminal": "org.kde.konsole.desktop",
    "input:keyboard_layouts": "us,br",
    "input:keyboard_variant": "intl,",
    "input:keyboard_options": "caps:escape",
    "input:kwin_switch_desktop_next": "Meta+F9",
    "input:kwin_switch_desktop_prev": "Meta+F8",
    "workspace:virtual_desktops": "4",
    "workspace:desktop_rows": "2",
    "workspace:screen_lock_auto": "false",
    "workspace:screen_lock_timeout_min": "17",
    "workspace:screen_lock_on_resume": "false",
    "workspace:notification_position": "TopRight",
    "workspace:notification_timeout_sec": "9",
    "workspace:power_dim_sec": "840",
    "workspace:power_screen_off_sec": "1260",
    "apps:kate.tab_width": "3",
    "apps:kate.indent_width": "3",
    "apps:kate.replace_tabs": "false",
    "apps:kate.show_spaces": "All",
    "apps:konsole.remember_window_size": "false",
    "apps:konsole.default_profile": "Prova.profile",
}


def cli(*args):
    result = subprocess.run([sys.executable, "-m", "configurador_linux", *map(str, args)],
                            stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=300)
    assert result.returncode == 0, f"{args}: {result.stdout}{result.stderr}"
    return result.stdout


def snapshot(dest):
    files = {}
    for rel in sorted(MANAGED_FILES):
        path = dest.config / rel
        files[rel] = path.read_bytes().hex() if path.is_file() else None
    return files


def statuses(dest, preset):
    plan = application.plan(dest, preset, profiles.flatten_modules(preset))
    return {item.key: (item.status, item.current, item.detail) for item in plan.items}


def effective():
    def busctl(*args):
        return subprocess.run(["busctl", "--user", "--json=short", *args], capture_output=True,
                              text=True, timeout=30).stdout.strip()

    desktops = busctl("get-property", "org.kde.KWin", "/VirtualDesktopManager",
                      "org.kde.KWin.VirtualDesktopManager", "count")
    rows = busctl("get-property", "org.kde.KWin", "/VirtualDesktopManager",
                  "org.kde.KWin.VirtualDesktopManager", "rows")
    keys = {}
    for name in ("Switch to Next Desktop", "Switch to Previous Desktop"):
        keys[name] = busctl("call", "org.kde.kglobalaccel", "/kglobalaccel", "org.kde.KGlobalAccel",
                            "shortcut", "as", "4", "kwin", name, "KWin", name)
    return {"desktops": desktops, "rows": rows, **keys}


def apply(dest, work):
    work.mkdir(mode=0o700)
    preset = {"schema_version": 2, "profile": "prova", "base": None,
              "environment": {k: dest.identity()[k] for k in
                              ("distribution", "architecture", "desktop", "session", "plasma")},
              "modules": profiles.unflatten_modules(VALUES), "programs": [], "resources": {},
              "removals": {"kde": [], "programs": []}}
    storage.export(work / "preset.json", preset)
    before = snapshot(dest)
    backups = set(dest.backups.list())
    plan = statuses(dest, preset)
    blocked = {key: value for key, value in plan.items() if value[0] == "bloqueado"}
    assert not blocked and snapshot(dest) == before, blocked
    output = cli("apply", work / "preset.json", "--all-prefs", "--yes")
    identifier, = set(dest.backups.list()) - backups
    after = statuses(dest, preset)
    pending = {key: value for key, value in after.items() if value[0] != "já conforme"}
    assert not pending, (pending, output)
    assert "Nenhuma mudança pendente" in cli("apply", work / "preset.json", "--all-prefs", "--yes")
    assert len(dest.backups.list()) == len(backups) + 1
    cli("capture", "-o", work / "captured.json", "--all-prefs", "--yes")
    captured = profiles.flatten_modules(storage.load(work / "captured.json"))
    wrong = {key: (value, captured.get(key)) for key, value in VALUES.items() if captured.get(key) != value}
    assert not wrong, wrong
    (work / "state.json").write_text(json.dumps({"backup": identifier, "before": before}))
    print(f"aplicados e recapturados {len(VALUES)} itens; antes do reinício: {effective()}")


def verify(dest, work):
    state = json.loads((work / "state.json").read_text())
    preset = storage.load(work / "preset.json")
    lost = {key: value for key, value in statuses(dest, preset).items() if value[0] != "já conforme"}
    print(f"após reinício: {effective()}")
    print(f"itens não mantidos após reinício: {lost or 'nenhum'}")
    cli("restore", state["backup"], "--replace-conflicts", "--yes")
    now = snapshot(dest)
    different = sorted(rel for rel in now if now[rel] != state["before"][rel])
    print(f"arquivos diferentes do original após restaurar: {different or 'nenhum'}")
    assert not lost and not different


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("phase", choices=("apply", "verify"))
    parser.add_argument("workspace", type=Path)
    args = parser.parse_args()
    assert os.geteuid() != 0
    {"apply": apply, "verify": verify}[args.phase](Destination(), args.workspace)


if __name__ == "__main__":
    main()
