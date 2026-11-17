"""Diagnóstico mínimo, somente leitura; não coleta usuário, hostname ou home."""

import json
import platform
import os
import shutil
import subprocess


def output(args):
    if not shutil.which(args[0]):
        return {"available": False}
    try:
        result = subprocess.run(args, capture_output=True, text=True, timeout=15, env={**os.environ, "LC_ALL": "C"})
        # Não incluir stderr: pode conter caminhos e informações não revisadas.
        return {"available": True, "returncode": result.returncode, "output": result.stdout.strip()}
    except subprocess.TimeoutExpired:
        return {"available": True, "error": "timeout"}


def inventory():
    release = platform.freedesktop_os_release()
    return {
        "distribution": {key: release.get(key) for key in ("ID", "VERSION_ID", "BUILD_ID")},
        "architecture": platform.machine(),
        "session_type": os.environ.get("XDG_SESSION_TYPE"),
        "desktop": os.environ.get("XDG_CURRENT_DESKTOP"),
        "virtualization": output(["systemd-detect-virt", "--vm"]),
        # O executável plasmashell pode inicializar Qt até com --version e
        # abortar via SSH sem display; consultar o pacote não abre uma GUI.
        "plasma": output(["pacman", "-Q", "plasma-workspace"]),
        "python": platform.python_version(),
        "packages": output(["pacman", "-Q", "python-pyside6", "qt6-base", "plasma-workspace", "yay"]),
        "repositories": output(["pacman-conf", "--repo-list"]),
        "tools": {name: bool(shutil.which(name)) for name in (
            "kreadconfig6", "kwriteconfig6", "plasma-apply-colorscheme",
            "plasma-apply-wallpaperimage", "qdbus6", "pkexec", "pacman", "yay",
        )},
    }


if __name__ == "__main__":
    print(json.dumps(inventory(), ensure_ascii=False, indent=2))
