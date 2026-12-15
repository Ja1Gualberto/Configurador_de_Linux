"""Testes de esquema v2, composição (base -> variação -> execução), ciclos e atualização segura."""

import base64
from hashlib import sha256
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

from PySide6.QtCore import QBuffer, QIODevice
from PySide6.QtGui import QImage

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from configurador_linux import presets, profiles, storage
from configurador_linux.security import Invalid

ENV = {"distribution": "arch", "architecture": "x86_64", "desktop": "KDE",
       "session": "wayland", "plasma": "6.8.3-1"}


def png_asset(color=0xff112233):
    img = QImage(4, 4, QImage.Format.Format_RGB32)
    img.fill(color)
    buf = QBuffer()
    buf.open(QIODevice.OpenModeFlag.WriteOnly)
    assert img.save(buf, "PNG")
    data = bytes(buf.data())
    digest = sha256(data).hexdigest()
    return digest, {"media_type": "image/png", "base64": base64.b64encode(data).decode("ascii")}


def prog(name, version="1.0-1", origin="repository", repository="extra"):
    return {"name": name, "version": version, "origin": origin,
            "repository": repository if origin == "repository" else None}


class ProfileCompositionTests(unittest.TestCase):
    def test_v1_remains_readable_and_resolves_directly(self):
        v1 = {
            "schema_version": 1,
            "environment": ENV,
            "modules": {"kde": {"colors": "BreezeLight"}},
            "programs": [prog("tree", "2.3.2-1")],
            "resources": {},
        }
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "simples.json"
            storage.export(path, v1)
            resolved = storage.load_resolved(path)
            self.assertEqual(resolved.effective, v1)
            self.assertEqual(resolved.chain, ("simples.json",))
            self.assertEqual(resolved.origins["kde:colors"], "simples.json")
            self.assertEqual(resolved.origins["program:tree"], "simples.json")

    def test_precedence_base_variation_and_runtime_choices(self):
        dig_base, asset_base = png_asset(0xff00aa00)
        dig_var, asset_var = png_asset(0xffaa0000)
        base = {
            "schema_version": 2,
            "profile": "base",
            "base": None,
            "environment": ENV,
            "modules": {"kde": {"colors": "BreezeLight", "icons": "breeze", "wallpaper": dig_base}},
            "programs": [prog("git", "2.48-1"), prog("vim", "9.1-1"), prog("htop", "3.3-1")],
            "resources": {dig_base: asset_base},
            "removals": {"kde": [], "programs": []},
        }
        variation = {
            "schema_version": 2,
            "profile": "trabalho",
            "base": "base.json",
            "environment": {**ENV, "distribution": "cachyos"},
            "modules": {"kde": {"colors": "BreezeDark", "wallpaper": dig_var}},
            "programs": [prog("vim", "9.1-2"), prog("neovim", "0.10-1")],
            "resources": {dig_var: asset_var},
            "removals": {"kde": ["icons"], "programs": ["htop"]},
        }
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            storage.export(root / "base.json", base)
            storage.export(root / "trabalho.json", variation)
            resolved = storage.load_resolved(root / "trabalho.json")

            eff = resolved.effective
            self.assertEqual(eff["schema_version"], 1)
            self.assertEqual(eff["modules"]["kde"], {"colors": "BreezeDark", "wallpaper": dig_var})
            self.assertEqual(set(eff["resources"]), {dig_var})
            self.assertEqual(
                [(p["name"], p["version"]) for p in eff["programs"]],
                [("git", "2.48-1"), ("neovim", "0.10-1"), ("vim", "9.1-2")],
            )
            self.assertEqual(resolved.chain, ("base.json", "trabalho.json"))
            self.assertEqual(resolved.removed, {"kde": ("icons",), "programs": ("htop",)})
            self.assertIn("substituiu", resolved.origins["kde:colors"])
            self.assertIn("substituiu", resolved.origins["program:vim"])
            self.assertTrue(any("difere do ambiente herdado" in w for w in resolved.warnings))

            prefs, pkgs, runtime_doc = profiles.apply_runtime_choices(
                resolved,
                profiles.RuntimeChoices(
                    preferences=frozenset({"colors"}),
                    packages=frozenset({"git", "neovim"}),
                    exclude_packages=frozenset({"git"}),
                ),
            )
            self.assertEqual(prefs, frozenset({"colors"}))
            self.assertEqual(pkgs, frozenset({"neovim"}))
            self.assertEqual(runtime_doc["modules"]["kde"], {"colors": "BreezeDark"})
            self.assertEqual([p["name"] for p in runtime_doc["programs"]], ["neovim"])
            self.assertEqual(runtime_doc["resources"], {})

    def test_circular_inheritance_and_unsafe_base_paths_are_rejected(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            a = {
                "schema_version": 2, "profile": "a", "base": "b.json", "environment": ENV,
                "modules": {"kde": {"colors": "BreezeLight"}}, "programs": [], "resources": {},
                "removals": {"kde": [], "programs": []},
            }
            b = {**a, "profile": "b", "base": "a.json"}
            storage.export(root / "a.json", a)
            storage.export(root / "b.json", b)
            with self.assertRaises(Invalid):
                storage.load_resolved(root / "a.json")

            (root / "link.json").symlink_to(root / "a.json")
            c = {**a, "profile": "c", "base": "link.json"}
            storage.export(root / "c.json", c)
            with self.assertRaises((OSError, Invalid)):
                storage.load_resolved(root / "c.json")

            for bad_base in ("/etc/passwd.json", "../fora.json", "sub/../../x.json", "base.txt"):
                bad = {**a, "base": bad_base}
                with self.subTest(bad_base=bad_base), self.assertRaises(Invalid):
                    presets.validate(bad)

    def test_contradictory_define_and_remove_in_same_layer_is_rejected(self):
        doc = {
            "schema_version": 2, "profile": "bad", "base": "base.json", "environment": ENV,
            "modules": {"kde": {"colors": "BreezeDark"}},
            "programs": [prog("vim")],
            "resources": {},
            "removals": {"kde": ["colors"], "programs": []},
        }
        with self.assertRaises(Invalid):
            presets.validate(doc)
        doc["removals"] = {"kde": [], "programs": ["vim"]}
        with self.assertRaises(Invalid):
            presets.validate(doc)

    def test_safe_update_checks_concurrency_and_blocks_symlinks(self):
        v1 = {
            "schema_version": 1, "environment": ENV,
            "modules": {"kde": {"colors": "BreezeLight"}}, "programs": [], "resources": {},
        }
        v1_new = {
            "schema_version": 1, "environment": ENV,
            "modules": {"kde": {"colors": "BreezeDark"}}, "programs": [], "resources": {},
        }
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "preset.json"
            storage.export(path, v1)
            _, raw = storage.load_raw(path)
            storage.update(path, raw, v1_new)
            self.assertEqual(storage.load(path), v1_new)
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)
            with self.assertRaises(Invalid):
                storage.update(path, raw, v1)
            alias = Path(tmp) / "alias.json"
            alias.symlink_to(path)
            with self.assertRaises((OSError, Invalid)):
                storage.update(alias, path.read_bytes(), v1)
