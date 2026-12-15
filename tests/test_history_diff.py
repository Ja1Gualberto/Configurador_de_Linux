"""Testes de comparação estruturada, recaptura revisável (CA-09) e histórico local em Git."""

import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from configurador_linux import comparison, git_history, services, storage
from configurador_linux.core import Environment, Inventory, Package, Selection
from configurador_linux.security import Invalid

ENV = {"distribution": "arch", "architecture": "x86_64", "desktop": "KDE",
       "session": "wayland", "plasma": "6.8.3-1"}


def make_inventory(colors="BreezeLight", extra_pkg=True):
    env = Environment("arch", "x86_64", "KDE", "wayland", "pessoa", "/home/pessoa", {}, "6.8.3-1")
    pkgs = {"tree": Package("tree", "2.3.2-1", "repository", "extra")}
    if extra_pkg:
        pkgs["cowsay"] = Package("cowsay", "3.8.4-1", "repository", "extra")
    return Inventory(env, {"colors": colors, "icons": "breeze"}, pkgs)


def run_git(cwd, *args):
    subprocess.run(["git", *args], cwd=cwd, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)


class DiffAndRecaptureTests(unittest.TestCase):
    def test_recapture_reports_differences_before_update(self):
        inv_old = make_inventory(colors="BreezeLight", extra_pkg=False)
        prev = services.review(inv_old, Selection(frozenset({"colors"}), frozenset({"tree"})))

        inv_new = make_inventory(colors="BreezeDark", extra_pkg=True)
        sel, missing = services.selection_from_preset(inv_new, prev)
        self.assertEqual(missing, ())
        self.assertEqual(sel.preferences, frozenset({"colors"}))
        self.assertEqual(sel.packages, frozenset({"tree"}))

        updated_sel = Selection(sel.preferences | {"icons"}, sel.packages | {"cowsay"})
        new_doc, diff = comparison.recapture(inv_new, updated_sel, prev)
        self.assertTrue(diff.changed)
        by_key = {(item.section, item.key): item.status for item in diff.items}
        self.assertEqual(by_key[("kde", "colors")], "alterado")
        self.assertEqual(by_key[("kde", "icons")], "adicionado")
        self.assertEqual(by_key[("programa", "cowsay")], "adicionado")
        text = comparison.format_diff(diff)
        self.assertIn("BreezeLight -> BreezeDark", text)
        self.assertEqual(new_doc["modules"]["kde"]["colors"], "BreezeDark")


class GitHistoryTests(unittest.TestCase):
    def _init_repo(self, root):
        run_git(root, "init")
        run_git(root, "config", "user.name", "Teste")
        run_git(root, "config", "user.email", "teste@example.invalid")

    def test_history_compare_and_explicit_commit_without_touching_backups(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            self._init_repo(root)
            preset_path = root / "meu-preset.json"
            p1 = {
                "schema_version": 1, "environment": ENV,
                "modules": {"kde": {"colors": "BreezeLight"}},
                "programs": [{"name": "tree", "version": "2.3.2-1", "origin": "repository", "repository": "extra"}],
                "resources": {},
            }
            p2 = {
                "schema_version": 1, "environment": ENV,
                "modules": {"kde": {"colors": "BreezeDark"}},
                "programs": [{"name": "tree", "version": "2.3.2-2", "origin": "repository", "repository": "extra"}],
                "resources": {},
            }
            storage.export(preset_path, p1)
            c1 = git_history.commit_preset(preset_path, "feat(presets): adiciona estado inicial")
            _, raw1 = storage.load_raw(preset_path)
            storage.update(preset_path, raw1, p2)

            # Diferença contra o disco antes de novo commit
            working_diff = git_history.compare(preset_path, c1)
            self.assertEqual(
                {(d.section, d.key): d.status for d in working_diff.items},
                {("kde", "colors"): "alterado", ("programa", "tree"): "alterado"},
            )

            # Outro arquivo em stage deve impedir commit para evitar incluir backups/logs
            other = root / "backup-privado.json"
            other.write_text("{}")
            run_git(root, "add", "backup-privado.json")
            with self.assertRaises(Invalid):
                git_history.commit_preset(preset_path, "tenta commitar com outro arquivo staged")
            run_git(root, "reset", "--", "backup-privado.json")

            c2 = git_history.commit_preset(preset_path, "feat(presets): atualiza cores e tree")
            entries = git_history.history(preset_path)
            self.assertEqual([e.commit for e in entries], [c2, c1])

            rev_diff = git_history.compare(preset_path, c1, c2)
            self.assertEqual(rev_diff.items, working_diff.items)

    def test_rejects_untrusted_or_secret_preset_in_git_history_and_commit_message(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            self._init_repo(root)
            preset_path = root / "preset.json"
            preset_path.write_text(json.dumps({"schema_version": 1, "command": "rm -rf /"}))
            run_git(root, "add", "preset.json")
            run_git(root, "commit", "-m", "commit invalido")
            rev = git_history.history(preset_path)[0].commit
            with self.assertRaises(Invalid):
                git_history.read_revision(preset_path, rev)

            valid = {
                "schema_version": 1, "environment": ENV,
                "modules": {"kde": {"colors": "BreezeLight"}}, "programs": [], "resources": {},
            }
            preset_path.write_text(json.dumps(valid))
            with self.assertRaises(Invalid):
                git_history.commit_preset(preset_path, "token ghp_" + "X" * 20)
            with self.assertRaises(Invalid):
                git_history.compare(preset_path, "--exec=evil")
