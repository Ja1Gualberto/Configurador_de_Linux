"""Testes do produto: inventário simulado, imagens sintéticas e destinos temporários."""

import base64
from dataclasses import replace
from hashlib import sha256
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import time
import unittest
from unittest.mock import Mock, patch

from PySide6.QtGui import QImage
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QFileDialog

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from configurador_linux import adapters, module_adapters, presets, services, storage
from configurador_linux.core import Environment, Inventory, Package, Selection
from configurador_linux.gui import CHECKED, Window
from configurador_linux.security import Invalid


def fixture():
    env = Environment("arch", "x86_64", "KDE", "wayland", "pessoa-local",
                      "/home/pessoa-local", {"yay": False}, "6.8.3-1")
    return Inventory(env, {"colors": "BreezeLight", "icons": "breeze"},
                     {"custom": Package("custom", "1-1", "external", None)})


def color_preset():
    return services.review(fixture(), Selection({"colors"}, set()))


def bus(image, plugin="org.kde.image"):
    return json.dumps({"data": [{"wallpaperPlugin": {"data": plugin}, "Image": {"data": image},
                                 "ImageDefault": {"data": ""}}]})


class InventoryTests(unittest.TestCase):
    def test_color_fallback_and_exclusion_do_not_leak_value(self):
        inv = Inventory(fixture().environment)
        sensitive = "ghp_" + "X" * 25
        run = Mock(side_effect=[" * BreezeDark\n * BreezeLight (current color scheme)", bus("")])
        adapters.preferences(inv, sensitive, "Noto Sans,10,-1,5,50,0,0,0,0,0", 1, run)
        self.assertEqual(inv.preferences["colors"], "BreezeLight")
        self.assertEqual(inv.preferences["wallpaper"], "default")
        self.assertNotIn("icons", inv.preferences)
        self.assertNotIn(sensitive, str(inv))
        self.assertTrue(inv.warnings)

    def test_unavailable_or_ambiguous_origin_is_not_aur(self):
        installed = "ok 1\nmulti 2\nold 1\ncustom 1"
        sync = "extra ok 1\ncore multi 2\nextra multi 2\nextra old 3"
        inv = Inventory(fixture().environment)
        adapters.packages(inv, Mock(side_effect=[installed, sync]))
        self.assertEqual([p.origin for p in inv.packages.values()],
                         ["repository", "unknown", "unknown", "external"])
        preset = services.review(inv, Selection(set(), {"custom"}, {"custom"}))
        self.assertEqual(preset["programs"][0]["origin"], "aur-user-confirmed")
        with self.assertRaises(Invalid):
            services.review(inv, Selection(set(), {"ok"}, {"ok"}))
        adapters.packages(inv, Mock(side_effect=[installed, Invalid()]))
        self.assertTrue(all(p.origin == "unknown" for p in inv.packages.values()))

    def test_unsupported_environment_does_not_query_preferences_or_inventory(self):
        with patch.object(adapters, "environment", return_value=replace(fixture().environment,
                                                                         desktop="COSMIC")), \
                patch.object(adapters, "query", side_effect=AssertionError), \
                patch.object(adapters, "packages") as packages, patch.object(os, "geteuid", return_value=1000):
            result = services.discover("", "", 1, "wayland")
            self.assertFalse(result.preferences)
            self.assertTrue(result.warnings)
            packages.assert_not_called()
            with self.assertRaises(Invalid):
                services.review(result, Selection({"colors"}, set()))

    def test_rescan_reads_fresh_qt_state_after_changes(self):
        with patch.object(adapters, "environment", return_value=fixture().environment), \
                patch.object(adapters, "qt_state", return_value={"icons": "new", "font": "new-font", "screens": 1}), \
                patch.object(adapters, "preferences") as prefs, patch.object(adapters, "packages"), \
                patch.object(module_adapters, "discover_modules"), patch.object(services, "discover_live"), \
                patch.object(os, "geteuid", return_value=1000):
            result = services.discover("old", "old-font", 1, "wayland")
            prefs.assert_called_once_with(result, "new", "new-font", 1, personal=False)

    def test_wallpaper_restricts_paths_and_removes_metadata(self):
        with TemporaryDirectory() as directory:
            root = Path(directory) / "wallpapers"
            root.mkdir()
            path = root / "imagem.png"
            image = QImage(4, 5, QImage.Format.Format_RGB32)
            image.fill(0xffeeaa)
            image.setText("Comment", "sintetico-pessoal")
            self.assertTrue(image.save(str(path)))
            digest, assets = adapters.wallpaper(lambda *a: bus(path.as_uri()), 1, root)
            data = base64.b64decode(assets[digest]["base64"])
            self.assertEqual(digest, sha256(data).hexdigest())
            self.assertFalse(QImage.fromData(data).textKeys())
            inv = fixture()
            inv.preferences["wallpaper"] = digest
            inv.resources = assets
            self.assertFalse(services.review(inv, Selection({"colors"}, set()))["resources"])
            preset = services.review(inv, Selection({"wallpaper"}, set()))
            self.assertEqual(presets.parse(json.dumps(preset).encode()), preset)
            preset["resources"][digest]["base64"] = base64.b64encode(data + b"!").decode()
            with self.assertRaises(Invalid):
                presets.validate(preset)
            (root / "link.png").symlink_to(path)
            for url in ((root / "link.png").as_uri(), (root.parent / "foto.png").as_uri(),
                        (root / ".." / "foto.png").as_uri(), "https://example.invalid/image.png"):
                with self.subTest(url=url), self.assertRaises(Invalid):
                    adapters.wallpaper(lambda *a: bus(url), 1, root)
            with self.assertRaises(Invalid):
                adapters.wallpaper(lambda *a: bus(path.as_uri()), 9, root)


class PresetTests(unittest.TestCase):
    def test_strict_schema_and_portability(self):
        doc = color_preset()
        data = json.dumps(doc).encode()
        self.assertNotIn(b"pessoa-local", data)
        self.assertEqual(doc["modules"]["kde"], {"colors": "BreezeLight"})
        for invalid in (data.replace(b'"schema_version": 1', b'"schema_version":1,"schema_version":1'),
                        data.replace(b'"schema_version": 1', b'"schema_version":true'),
                        data.replace(b'"colors"', b'"command"'), b'[]',
                        data.replace(b"BreezeLight", b"/home/pessoa-local"),
                        data.replace(b'"resources": {}', b'"resources":{"../../x":{}}')):
            with self.subTest(data=invalid), self.assertRaises(Invalid):
                presets.parse(invalid)

    def test_never_overwrites_or_follows_symlinks(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            folder = root / "ok"
            folder.mkdir()
            dest = folder / "preset.json"
            storage.export(dest, color_preset())
            before = dest.read_bytes()
            self.assertEqual(storage.load(dest), color_preset())
            self.assertEqual(dest.stat().st_mode & 0o777, 0o600)
            (root / "link").symlink_to(folder)
            (folder / "alias.json").symlink_to(dest)
            for path in (dest, folder / "alias.json", root / "link" / "out.json",
                         folder / ".." / "out.json", folder / "preset.ini"):
                with self.subTest(path=path), self.assertRaises((OSError, Invalid)):
                    storage.export(path, color_preset())
            self.assertEqual(dest.read_bytes(), before)
            os.mkfifo(folder / "pipe.json")
            for path in (folder / "alias.json", folder / "pipe.json"):
                with self.assertRaises((OSError, Invalid)):
                    storage.load(path)


class InterfaceTests(unittest.TestCase):
    def test_changes_require_new_review_and_only_checked_items_leave_gui(self):
        with patch.dict(os.environ, {"QT_QPA_PLATFORM": "offscreen"}), TemporaryDirectory() as folder:
            app = QApplication.instance() or QApplication([])
            window = Window(lambda *args: fixture())

            def wait():
                deadline = time.monotonic() + 5
                while window.task and time.monotonic() < deadline:
                    QTest.qWait(10)
                self.assertIsNone(window.task)

            wait()
            window.select.click()
            window.review()
            self.assertEqual(window.pages.currentIndex(), 1)
            window.tree.topLevelItem(0).setCheckState(0, CHECKED)
            window.review()
            window.consent.click()
            window.pages.setCurrentIndex(1)
            window.tree.topLevelItem(2).setCheckState(0, CHECKED)
            window.filter.setText("cores")
            window.review()
            self.assertFalse(window.save.isEnabled())
            window.consent.click()
            path = Path(folder) / "resultado.json"
            with patch.object(QFileDialog, "getSaveFileName", return_value=(str(path), "")):
                window.save.click()
            wait()
            self.assertEqual(storage.load(path)["programs"], [
                {"name": "custom", "version": "1-1", "origin": "external", "repository": None}])
            self.assertEqual(storage.load(path)["modules"]["kde"], {"colors": "BreezeLight"})
            window.close()
            app.processEvents()
