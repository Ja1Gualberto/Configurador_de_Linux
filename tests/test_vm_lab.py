"""Testes isolados: nenhum QEMU ou comando administrativo real é executado."""

import importlib.util
import io
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
import tempfile
import unittest
from unittest.mock import MagicMock, patch


SPEC = importlib.util.spec_from_file_location("lab", Path(__file__).resolve().parents[1] / "experiments/vms/lab.py")
lab = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(lab)


class LabTests(unittest.TestCase):
    def test_project_directory_rejected(self):
        with self.assertRaises(ValueError):
            lab.laboratory(lab.PROJECT / "unsafe", create=True)

    def test_existing_content_not_adopted(self):
        with tempfile.TemporaryDirectory() as directory:
            Path(directory, "personal.txt").touch()
            with self.assertRaises(ValueError):
                lab.laboratory(directory, create=True)

    def test_managed_private_directory(self):
        with tempfile.TemporaryDirectory() as directory:
            root = lab.laboratory(Path(directory) / "lab", create=True)
            self.assertEqual(lab.laboratory(root), root)
            self.assertEqual(root.stat().st_mode & 0o777, 0o700)

    def test_symlink_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory, "target")
            target.mkdir()
            link = Path(directory, "link")
            link.symlink_to(target, target_is_directory=True)
            with self.assertRaises(ValueError):
                lab.laboratory(link, create=True)

    def test_iso_symlink_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            root = lab.laboratory(Path(directory) / "lab", create=True)
            target = Path(directory, "personal.iso")
            target.write_bytes(b"data")
            (root / lab.IMAGES["arch"]["filename"]).symlink_to(target)
            with self.assertRaises(ValueError):
                lab.download(root, "arch")
            self.assertEqual(target.read_bytes(), b"data")

    def test_corrupt_existing_iso_preserved(self):
        with tempfile.TemporaryDirectory() as directory:
            root = lab.laboratory(Path(directory) / "lab", create=True)
            iso = root / lab.IMAGES["arch"]["filename"]
            iso.write_bytes(b"invalid")
            with patch.object(lab.subprocess, "run") as run:
                with self.assertRaises(ValueError):
                    lab.download(root, "arch")
                run.assert_not_called()
            self.assertEqual(iso.read_bytes(), b"invalid")

    def test_command_has_no_host_share_or_physical_disk(self):
        with tempfile.TemporaryDirectory() as directory:
            args = lab.command(Path(directory), "arch", False)
            text = " ".join(args)
            self.assertIn("127.0.0.1:2222", text)
            self.assertIn("4096", args)
            self.assertNotIn("-virtfs", args)
            self.assertNotIn("/dev/", text)
            self.assertNotIn("sudo", text)

    def test_unverified_iso_cannot_boot(self):
        with tempfile.TemporaryDirectory() as directory:
            iso = Path(directory, lab.IMAGES["cachyos"]["filename"])
            iso.write_bytes(b"invalid")
            with self.assertRaises(ValueError):
                lab.command(Path(directory), "cachyos", True)

    def test_root_refused(self):
        with patch.object(lab.os, "geteuid", return_value=0):
            with self.assertRaises(SystemExit), patch.object(lab.subprocess, "run") as run, redirect_stderr(io.StringIO()):
                lab.main(["prepare", "arch"])
            run.assert_not_called()

    def test_non_private_directory_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            root = lab.laboratory(Path(directory) / "lab", create=True)
            root.chmod(0o755)
            with self.assertRaises(ValueError):
                lab.laboratory(root)

    def test_single_vm_lock(self):
        with tempfile.TemporaryDirectory() as directory:
            root = lab.laboratory(Path(directory) / "lab", create=True)
            with (root / ".vm.lock").open("a") as lock:
                lab.fcntl.flock(lock, lab.fcntl.LOCK_EX | lab.fcntl.LOCK_NB)
                with patch.object(lab.subprocess, "run") as run, redirect_stderr(io.StringIO()):
                    self.assertEqual(lab.main(["run", "arch", "--directory", str(root)]), 1)
                run.assert_not_called()

    def test_failed_download_does_not_create_final_iso(self):
        with tempfile.TemporaryDirectory() as directory:
            root = lab.laboratory(Path(directory) / "lab", create=True)
            partial = root / (lab.IMAGES["arch"]["filename"] + ".part")
            partial.write_bytes(b"incomplete")
            with patch.object(lab.subprocess, "run"):
                with self.assertRaises(ValueError):
                    lab.download(root, "arch")
            self.assertTrue(partial.exists())
            self.assertFalse((root / lab.IMAGES["arch"]["filename"]).exists())

    def test_external_backing_disk_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            root = lab.laboratory(Path(directory) / "lab", create=True)
            vm = root / "arch"
            vm.mkdir()
            (vm / "system.qcow2").touch()
            info = b'{"format":"qcow2", "virtual-size":42949672960, "backing-filename":"/dev/sda"}'
            with patch.object(lab.subprocess, "check_output", return_value=info):
                with self.assertRaises(ValueError):
                    lab.prepare(root, "arch")
            self.assertFalse((vm / "OVMF_VARS.fd").exists())

    def test_unknown_seed_distribution_refused(self):
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaises(ValueError):
                lab.seed(Path(directory), "unknown")

    def test_keyboard_shift_and_newline(self):
        events = lab.keyboard_events("A:\n")
        codes = [event["data"]["key"]["data"] for event in events]
        self.assertEqual(codes, ["shift", "a", "a", "shift", "shift", "semicolon", "semicolon", "shift", "ret", "ret"])
        self.assertEqual(events[0]["data"]["down"], True)
        self.assertEqual(events[-1]["data"]["down"], False)

    def test_keyboard_unknown_input_refused(self):
        with self.assertRaises(ValueError):
            lab.keyboard_events("á")

    def test_debug_console_requires_live_installer(self):
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaises(ValueError):
                lab.command(Path(directory), "cachyos", False, debug_console=True)

    def test_debug_console_avoids_copy_to_ram(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            with patch.object(lab, "digest", return_value=lab.IMAGES["cachyos"]["sha256"]):
                with patch.object(lab, "live_boot_files", return_value=[root / "kernel", root / "initrd"]):
                    args = lab.command(root, "cachyos", True, debug_console=True)
            parameters = args[args.index("-append") + 1]
            self.assertIn("systemd.unit=multi-user.target", parameters)
            self.assertIn("systemd.debug_shell=ttyS0", parameters)
            self.assertIn("systemd.mask=systemd-firstboot.service", parameters)
            self.assertNotIn("copytoram", parameters)

    def test_arch_debug_console_uses_arch_iso_identifier(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            with patch.object(lab, "digest", return_value=lab.IMAGES["arch"]["sha256"]):
                with patch.object(lab, "live_boot_files", return_value=[root / "kernel", root / "initrd"]):
                    args = lab.command(root, "arch", True, debug_console=True)
            self.assertIn("archisosearchuuid=2026-11-01-08-42-25-00", args[args.index("-append") + 1])

    def test_unverified_iso_cannot_extract_debug_kernel(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / lab.IMAGES["arch"]["filename"]).write_bytes(b"invalid")
            with patch.object(lab, "live_boot_files") as extract:
                with self.assertRaises(ValueError):
                    lab.command(root, "arch", True, debug_console=True)
                extract.assert_not_called()

    def test_qmp_arguments_are_only_sent_with_operation(self):
        with tempfile.TemporaryDirectory() as directory:
            stream = MagicMock()
            stream.readline.side_effect = [
                b'{"QMP":{}}\n', b'{"return":{}}\n',
                b'{"event":"DISPLAY_CHANGED"}\n', b'{"return":{}}\n',
            ]
            client = MagicMock()
            client.makefile.return_value.__enter__.return_value = stream
            context = MagicMock()
            context.__enter__.return_value = client
            arguments = {"filename": str(Path(directory) / "synthetic.png"), "format": "png"}
            with patch.object(lab.socket, "socket", return_value=context):
                self.assertEqual(lab.qmp(Path(directory), "arch", "screendump", arguments), {})
            requests = [lab.json.loads(call.args[0]) for call in stream.write.call_args_list]
            self.assertEqual(requests, [
                {"execute": "qmp_capabilities"},
                {"execute": "screendump", "arguments": arguments},
            ])

    def test_existing_seed_preserved(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            vm = root / "arch"
            vm.mkdir()
            image = vm / "cloud-seed.img"
            image.write_bytes(b"original")
            with self.assertRaises(ValueError):
                lab.seed(root, "arch")
            self.assertEqual(image.read_bytes(), b"original")

    def test_seed_contains_only_public_key(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            vm = root / "arch"
            vm.mkdir()
            (vm / "lab_ed25519").write_text("synthetic-private-content")
            (vm / "lab_ed25519.pub").write_text("ssh-ed25519 SYNTHETIC test-fixture\n")
            observed = []

            def run(args, **kwargs):
                if args[0] == "mcopy":
                    observed.append(Path(args[3]).read_text())

            with patch.object(lab.subprocess, "run", side_effect=run), redirect_stdout(io.StringIO()):
                lab.seed(root, "arch")
            self.assertIn("ssh-ed25519 SYNTHETIC", observed[0])
            self.assertNotIn("synthetic-private-content", observed[0])
            self.assertIn("ssh_pwauth: false", observed[0])
            self.assertEqual((vm / "cloud-seed.img").stat().st_size, 4 * 1024**2)


if __name__ == "__main__":
    unittest.main()
