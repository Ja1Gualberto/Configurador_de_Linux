"""Exercita KConfig com dados sintéticos e sem escrever nas preferências do KDE."""

import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory


PREFERENCES = (
    ("Icons", "Theme", "breeze-dark"),
    ("General", "font", "Noto Sans,11,-1,5,400,0,0,0,0,0,0,0,0,0,0,1"),
)


def run_probe():
    with TemporaryDirectory(prefix="clab-kconfig-") as tmp:
        root = Path(tmp)
        config = root / "kdeglobals"
        backup = root / "backup"
        env = dict(os.environ, XDG_CONFIG_HOME=tmp, XDG_CONFIG_DIRS=tmp)

        def tool(binary, group, key, *options):
            return subprocess.check_output(
                [binary, "--file", str(config), "--group", group, "--key", key, *options],
                env=env, text=True, timeout=15,
            ).rstrip("\n")

        def require(condition, message):
            if not condition:
                raise RuntimeError(message)

        config.write_text("[LabProbe]\nUnmanaged=sentinel\n", encoding="utf-8")
        backup.write_bytes(config.read_bytes())
        for group, key, value in PREFERENCES:
            original = tool("kreadconfig6", group, key, "--default", "__CLAB_ABSENT__")
            require(original == "__CLAB_ABSENT__", f"Valor inicial inesperado: {group}/{key}")
            tool("kwriteconfig6", group, key, value)
            require(tool("kreadconfig6", group, key) == value, f"Escrita não verificada: {group}/{key}")
            applied = config.read_bytes()
            tool("kwriteconfig6", group, key, value)
            require(config.read_bytes() == applied, f"Reaplicação mudou o conteúdo: {group}/{key}")
            print(f"Leitura, escrita e reaplicação: {group}/{key}")
        require(
            tool("kreadconfig6", "LabProbe", "Unmanaged") == "sentinel",
            "A preferência não gerenciada não foi preservada.",
        )
        config.write_bytes(backup.read_bytes())
        require(config.read_bytes() == backup.read_bytes(), "Arquivo restaurado difere do backup.")
        for group, key, _ in PREFERENCES:
            restored = tool("kreadconfig6", group, key, "--default", "__CLAB_ABSENT__")
            require(restored == "__CLAB_ABSENT__", f"Preferência deveria estar ausente: {group}/{key}")
        print("Backup restaurado byte a byte; preferências reais não foram escritas.")


def main():
    if os.geteuid() == 0:
        sys.exit("Execute como usuário comum, nunca como root.")
    vm = subprocess.run(
        ["systemd-detect-virt", "--vm"], capture_output=True, text=True, timeout=5,
    )
    if vm.returncode != 0:
        sys.exit("Execute em VM descartável.")
    run_probe()


if __name__ == "__main__":
    main()
