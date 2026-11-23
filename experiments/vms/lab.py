"""Laboratório descartável da etapa 0; nunca administra discos físicos."""

import argparse
import fcntl
import hashlib
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import tempfile


PROJECT = Path(__file__).resolve().parents[2]
DEFAULT_DIRECTORY = Path.home() / ".local/share/configurador-linux-lab"
IMAGES = {
    "arch": {
        "filename": "archlinux-2026.11.01-x86_64.iso",
        "url": "https://geo.mirror.pkgbuild.com/iso/2026.11.01/archlinux-2026.11.01-x86_64.iso",
        "sha256": "01bcdcf01af2f7d58f2794899c834770d25c9bfc945bd092b32bb66672a4a216",
        "source": "https://archlinux.org/iso/2026.11.01/sha256sums.txt",
        "port": 2222,
        "kernel": "linux",
        "boot_uuid": "2026-11-01-08-42-25-00",
    },
    "cachyos": {
        "filename": "cachyos-desktop-linux-260809.iso",
        "url": "https://iso.cachyos.org/desktop/260809/cachyos-desktop-linux-260809.iso",
        "sha256": "959f6577f45e25ee9fd8c220fd221b08e4ea79412c7315c0f922dd6d86d5e33c",
        "source": "https://iso.cachyos.org/desktop/260809/cachyos-desktop-linux-260809.iso.sha256",
        "port": 2223,
        "kernel": "linux-cachyos",
        "boot_uuid": "2026-08-09-15-47-03-00",
    },
}
MARKER = "configurador-linux-lab-v1\n"


def safe_path(path):
    path = Path(os.path.abspath(path))
    if path.resolve() != path:
        raise ValueError("Links simbólicos não são permitidos no laboratório.")
    return path


def laboratory(directory, create=False):
    root = safe_path(directory)
    if root == PROJECT or PROJECT in root.parents or root in PROJECT.parents:
        raise ValueError("O laboratório deve ficar fora do repositório.")
    marker = safe_path(root / ".laboratory")
    if not marker.exists():
        if not create:
            raise ValueError("Laboratório ainda não preparado.")
        if root.exists() and any(root.iterdir()):
            raise ValueError("Não é permitido assumir uma pasta existente com conteúdo.")
        root.mkdir(parents=True, mode=0o700, exist_ok=True)
        with marker.open("x") as stream:
            stream.write(MARKER)
    if marker.read_text() != MARKER:
        raise ValueError("Identificação de laboratório inválida.")
    if root.stat().st_uid != os.getuid() or root.stat().st_mode & 0o077:
        raise ValueError("A pasta do laboratório deve ser privada (modo 700).")
    return root


def digest(path):
    with safe_path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def download(root, distro):
    image = IMAGES[distro]
    target = safe_path(root / image["filename"])
    if target.exists():
        if digest(target) != image["sha256"]:
            raise ValueError("ISO existente não corresponde ao hash; não será sobrescrita.")
        print(f"{distro}: ISO já verificada.", flush=True)
        return
    partial = safe_path(root / (image["filename"] + ".part"))
    subprocess.run([
        "curl", "--fail", "--location", "--proto", "=https", "--proto-redir", "=https",
        "--connect-timeout", "30", "--max-time", "3600", "--retry", "2",
        "--continue-at", "-", "--output", str(partial), image["url"],
    ], check=True)
    if digest(partial) != image["sha256"]:
        raise ValueError("Hash incorreto. ISO parcial preservada para investigação; boot bloqueado.")
    partial.rename(target)
    print(f"{distro}: ISO verificada por SHA-256.", flush=True)


def prepare(root, distro):
    vm = safe_path(root / distro)
    vm.mkdir(mode=0o700, exist_ok=True)
    disk = safe_path(vm / "system.qcow2")
    if not disk.exists():
        subprocess.run(["qemu-img", "create", "-f", "qcow2", str(disk), "40G"], check=True)
    info = json.loads(subprocess.check_output(["qemu-img", "info", "--output=json", str(disk)]))
    if info["format"] != "qcow2" or info["virtual-size"] != 40 * 1024**3 or "backing-filename" in info:
        raise ValueError("Disco inesperado; recusando usar ou substituir.")
    variables = safe_path(vm / "OVMF_VARS.fd")
    if not variables.exists():
        firmware = Path("/usr/share/edk2/x64/OVMF_VARS.4m.fd")
        with variables.open("xb") as stream, firmware.open("rb") as source:
            shutil.copyfileobj(source, stream)
    print(f"{distro}: disco e UEFI preparados em {vm}", flush=True)


def seed(root, distro):
    if distro not in IMAGES:
        raise ValueError("Distribuição não prevista no laboratório.")
    vm = safe_path(root / distro)
    image = safe_path(vm / "cloud-seed.img")
    key = safe_path(vm / "lab_ed25519")
    public = safe_path(vm / "lab_ed25519.pub")
    if image.exists():
        raise ValueError("Seed já existe; não será sobrescrito.")
    if not key.exists():
        if public.exists():
            raise ValueError("Chave pública existente sem o par privado; investigar antes de continuar.")
        subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-C", "configurador-lab", "-f", str(key)], check=True)
    public_key = public.read_text().strip()
    if not public_key.startswith("ssh-ed25519 ") or "\n" in public_key:
        raise ValueError("Chave pública de laboratório inválida.")
    with tempfile.TemporaryDirectory(dir=vm, prefix="seed-") as temporary:
        temporary = Path(temporary)
        (temporary / "user-data").write_text(
            "#cloud-config\ndisable_root: false\nssh_pwauth: false\nusers:\n"
            "  - name: root\n    ssh_authorized_keys:\n      - " + public_key + "\n"
        )
        (temporary / "meta-data").write_text(
            f"instance-id: configurador-{distro}-live-v1\nlocal-hostname: {distro}-live-lab\n"
        )
        disk = temporary / "cloud-seed.img"
        with disk.open("xb") as stream:
            stream.truncate(4 * 1024**2)
        subprocess.run(["mformat", "-i", str(disk), "-v", "CIDATA", "-T", "8192", "::"], check=True)
        subprocess.run(["mcopy", "-i", str(disk), str(temporary / "user-data"), str(temporary / "meta-data"), "::"], check=True)
        disk.rename(image)
    print(f"Seed {distro} criado; chave exclusiva do laboratório, fora do Git.")


def live_boot_files(root, distro):
    image = IMAGES[distro]
    iso = safe_path(root / image["filename"])
    kernel = image["kernel"]
    vm = safe_path(root / distro)
    results = []
    with tempfile.TemporaryDirectory(dir=vm, prefix="boot-") as temporary:
        for source, name in (
            (f"arch/boot/x86_64/vmlinuz-{kernel}", "live-vmlinuz"),
            (f"arch/boot/x86_64/initramfs-{kernel}.img", "live-initramfs"),
        ):
            extracted = Path(temporary) / name
            with extracted.open("xb") as stream:
                subprocess.run(["bsdtar", "-xOf", str(iso), source], stdout=stream, check=True)
            target = safe_path(vm / name)
            if target.exists():
                if digest(target) != digest(extracted):
                    raise ValueError("Arquivo de boot existente difere da ISO; preservado para revisão.")
            else:
                extracted.rename(target)
            results.append(target)
    return results


def command(root, distro, installer, cloud_init=False, debug_console=False):
    vm = safe_path(root / distro)
    args = [
        "qemu-system-x86_64", "-name", f"configurador-{distro}",
        "-machine", "q35,accel=kvm", "-cpu", "host", "-smp", "2", "-m", "4096",
        "-drive", "if=pflash,format=raw,readonly=on,file=/usr/share/edk2/x64/OVMF_CODE.4m.fd",
        "-drive", f"if=pflash,format=raw,file={safe_path(vm / 'OVMF_VARS.fd')}",
        "-drive", f"if=virtio,format=qcow2,file={safe_path(vm / 'system.qcow2')}",
        "-netdev", f"user,id=net0,hostfwd=tcp:127.0.0.1:{IMAGES[distro]['port']}-:22",
        "-device", "virtio-net-pci,netdev=net0", "-device", "virtio-vga",
        "-device", "qemu-xhci", "-device", "usb-tablet", "-display", "gtk,gl=off",
        "-qmp", f"unix:{safe_path(vm / 'qmp.sock')},server=on,wait=off",
        "-serial", f"unix:{safe_path(vm / 'serial.sock')},server=on,wait=off",
        "-monitor", "none",
    ]
    if installer:
        iso = safe_path(root / IMAGES[distro]["filename"])
        if digest(iso) != IMAGES[distro]["sha256"]:
            raise ValueError("ISO não verificada; boot bloqueado.")
        args += ["-drive", f"media=cdrom,format=raw,readonly=on,file={iso}", "-boot", "order=d"]
    else:
        args += ["-boot", "order=c"]
    if cloud_init:
        if not installer:
            raise ValueError("Seed permitido apenas no boot da ISO live.")
        image = safe_path(vm / "cloud-seed.img")
        if not image.is_file():
            raise ValueError("Crie primeiro o seed da VM com a ação seed.")
        args += ["-drive", f"if=virtio,format=raw,readonly=on,file={image}"]
    if debug_console:
        if not installer:
            raise ValueError("Console de diagnóstico permitido somente no live descartável.")
        kernel, initrd = live_boot_files(root, distro)
        # Sem copytoram: manter a ISO no disco, poupando a RAM do convidado.
        args += [
            "-kernel", str(kernel), "-initrd", str(initrd), "-append",
            f"archisobasedir=arch archisosearchuuid={IMAGES[distro]['boot_uuid']} "
            "cow_spacesize=2G module_blacklist=pcspkr console=tty0 console=ttyS0,115200 "
            "systemd.debug_shell=ttyS0 systemd.mask=serial-getty@ttyS0.service "
            "systemd.unit=multi-user.target systemd.mask=systemd-firstboot.service",
        ]
    return args


def qmp(root, distro, operation, arguments=None):
    with socket.socket(socket.AF_UNIX) as client:
        client.settimeout(5)
        client.connect(str(safe_path(root / distro / "qmp.sock")))
        with client.makefile("rwb", buffering=0) as stream:
            json.loads(stream.readline())
            for request in ("qmp_capabilities", operation):
                payload = {"execute": request}
                if request == operation and arguments is not None:
                    payload["arguments"] = arguments
                stream.write(json.dumps(payload).encode() + b"\n")
                while True:
                    reply = json.loads(stream.readline())
                    if "error" in reply:
                        raise ValueError(str(reply["error"]))
                    if "return" in reply:
                        break
            return reply["return"]


def keyboard_events(text):
    """Eventos ASCII; cadenciar o envio ao PS/2 e nunca registrar seu conteúdo."""
    plain = {
        " ": "spc", "\n": "ret", "-": "minus", "=": "equal", "/": "slash",
        ";": "semicolon", "'": "apostrophe", "[": "bracket_left",
        "]": "bracket_right", "\\": "backslash", "`": "grave_accent",
        ",": "comma", ".": "dot",
    }
    shifted = dict(zip("!@#$%^&*()_+?:\"{}|~<>", "1234567890-= /;'[]\\`,.".replace(" ", ""), strict=True))
    events = []

    def key(code, down):
        events.append({"type": "key", "data": {"down": down, "key": {"type": "qcode", "data": code}}})

    for char in text:
        shift = char.isupper() or char in shifted
        base = shifted.get(char, char.lower())
        code = base if base.isascii() and base.isalnum() else plain.get(base)
        if code is None:
            raise ValueError("O console de prova aceita somente texto ASCII conhecido.")
        if shift:
            key("shift", True)
        key(code, True)
        key(code, False)
        if shift:
            key("shift", False)
    return events


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["download", "prepare", "seed", "run", "status", "shutdown", "snapshot"])
    parser.add_argument("distro", choices=IMAGES)
    parser.add_argument("--directory", type=Path, default=DEFAULT_DIRECTORY)
    parser.add_argument("--installer", action="store_true", help="Iniciar pela ISO oficial")
    parser.add_argument("--cloud-init", action="store_true", help="Anexar seed SSH à ISO live")
    parser.add_argument("--debug-console", action="store_true", help="Console root serial da ISO live, sem GUI")
    args = parser.parse_args(argv)
    if os.geteuid() == 0:
        parser.error("Execute como usuário comum, nunca como root.")
    os.umask(0o077)
    try:
        root = laboratory(args.directory, create=args.action in ("download", "prepare"))
        if "," in str(root):
            raise ValueError("O caminho não pode conter vírgula (sintaxe do QEMU).")
        if len(os.fsencode(root / args.distro / "serial.sock")) >= 104:
            raise ValueError("Caminho longo demais para sockets Unix; escolha uma pasta menor.")
        if args.action == "download":
            download(root, args.distro)
        elif args.action in ("status", "shutdown"):
            operation = "query-status" if args.action == "status" else "system_powerdown"
            print(json.dumps(qmp(root, args.distro, operation), ensure_ascii=False))
        else:
            with safe_path(root / ".vm.lock").open("a") as lock:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                if args.action == "prepare":
                    prepare(root, args.distro)
                elif args.action == "seed":
                    seed(root, args.distro)
                elif args.action == "snapshot":
                    vm = safe_path(root / args.distro)
                    # Apenas offline; manter o par disco + variáveis UEFI.
                    backup = safe_path(vm / "OVMF_VARS.baseline.fd")
                    if backup.exists():
                        raise ValueError("Baseline já existe; não será substituída.")
                    subprocess.run(["qemu-img", "snapshot", "-c", "baseline", str(safe_path(vm / "system.qcow2"))], check=True)
                    with backup.open("xb") as target, safe_path(vm / "OVMF_VARS.fd").open("rb") as source:
                        shutil.copyfileobj(source, target)
                    print("Baseline offline criada; isso não comprova instalação ou validação do KDE.")
                elif args.action == "run":
                    prepare(root, args.distro)
                    subprocess.run(command(root, args.distro, args.installer, args.cloud_init, args.debug_console), check=True)
        return 0
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        print(f"Erro: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
