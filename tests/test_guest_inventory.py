import importlib.util
from pathlib import Path
import subprocess
import unittest
from unittest.mock import patch


SPEC = importlib.util.spec_from_file_location("guest_inventory", Path(__file__).resolve().parents[1] / "experiments/vms/guest_inventory.py")
inventory = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(inventory)


class InventoryTests(unittest.TestCase):
    def test_missing_tool_not_executed(self):
        with patch.object(inventory.shutil, "which", return_value=None), patch.object(inventory.subprocess, "run") as run:
            self.assertEqual(inventory.output(["absent-tool"]), {"available": False})
            run.assert_not_called()

    def test_timeout_is_explicit(self):
        with patch.object(inventory.shutil, "which", return_value="/usr/bin/tool"):
            with patch.object(inventory.subprocess, "run", side_effect=subprocess.TimeoutExpired("tool", 15)):
                self.assertEqual(inventory.output(["tool"])["error"], "timeout")

    def test_stderr_is_not_exported(self):
        result = subprocess.CompletedProcess(["tool"], 1, stdout="known value\n", stderr="synthetic sensitive path")
        with patch.object(inventory.shutil, "which", return_value="/usr/bin/tool"):
            with patch.object(inventory.subprocess, "run", return_value=result):
                data = inventory.output(["tool"])
        self.assertEqual(data["output"], "known value")
        self.assertNotIn("sensitive", str(data))

    def test_machine_identifiers_not_included(self):
        environment = {"USER": "synthetic-user", "HOME": "/synthetic/home", "HOSTNAME": "synthetic-host"}
        with patch.dict(inventory.os.environ, environment, clear=True):
            with patch.object(inventory, "output", return_value={"available": False}):
                with patch.object(inventory.platform, "freedesktop_os_release", return_value={"ID": "arch", "PRIVATE_FIELD": "private"}):
                    data = inventory.inventory()
        self.assertFalse(any(value in str(data) for value in environment.values()))
        self.assertNotIn("private", str(data))

    def test_plasma_version_does_not_start_graphical_shell(self):
        with patch.object(inventory, "output", return_value={"available": False}) as output:
            with patch.object(inventory.platform, "freedesktop_os_release", return_value={"ID": "arch"}):
                inventory.inventory()
        commands = [call.args[0] for call in output.call_args_list]
        self.assertIn(["pacman", "-Q", "plasma-workspace"], commands)
        self.assertFalse(any(command[0] == "plasmashell" for command in commands))


if __name__ == "__main__":
    unittest.main()
