"""Áreas da sessão com serviços simulados: nada é enviado ao Plasma, KScreen, áudio ou /etc."""

import io
import json
from hashlib import sha256
from pathlib import Path
from unittest.mock import patch
import sys
import tempfile
import time
import unittest

from PySide6.QtCore import QBuffer, QIODevice
from PySide6.QtGui import QImage

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from configurador_linux import adapters, application, live, package_bridge, profiles, services, storage, structured
from configurador_linux.core import Environment, Inventory, Selection
from configurador_linux.images import clean_image
from configurador_linux.kde_apply import Destination
from configurador_linux.module_specs import validate_field
from configurador_linux.security import Invalid

IDENTITY = {"distribution": "arch", "architecture": "x86_64", "desktop": "KDE",
            "session": "wayland", "plasma": "6.8.3", "uid": 1000, "home": "/home/nova"}


def png(color):
    image = QImage(8, 8, QImage.Format.Format_RGB32)
    image.fill(color)
    out = QBuffer()
    out.open(QIODevice.OpenModeFlag.WriteOnly)
    image.save(out, "PNG")
    return bytes(out.data())


PANEL = {"screen": 0, "location": "top", "height": 40, "alignment": "center", "lengthMode": "fill",
         "floating": False, "hiding": "none",
         "widgets": [{"type": "org.kde.plasma.kickoff", "settings": {}},
                     {"type": "org.kde.plasma.icontasks",
                      "settings": {"launchers": "applications:org.kde.dolphin.desktop"}}]}
LAYOUT = [{"name": "DP-1", "enabled": True, "mode": "1920x1080@60", "x": 0, "y": 0, "scale": 1.0,
           "rotation": "none", "priority": 1}]


class Session:
    """Estado mínimo de uma sessão com três telas."""

    def __init__(self):
        self.panels = [{**PANEL, "location": "bottom", "widgets": []}]
        self.walls = ["", "", ""]
        self.mode = "1"
        self.sink = {"name": "placa", "mute": False, "volume": {"front-left": {"value_percent": "30%"}}}
        self.calls = []

    def run(self, *args, overrides=None, timeout=15):
        self.calls.append(args)
        if args[0] == "pactl":
            if args[1] == "get-default-sink":
                return "placa"
            if args[1] == "--format=json":
                return json.dumps([self.sink])
            if args[1] == "set-sink-volume":
                self.sink["volume"] = {"front-left": {"value_percent": args[3]}}
            if args[1] == "set-sink-mute":
                self.sink["mute"] = args[3] == "1"
            return ""
        if args[0] == "kscreen-doctor":
            if args[1] == "-j":
                return json.dumps({"outputs": [{
                    "name": "DP-1", "connected": True, "enabled": True, "pos": {"x": 0, "y": 0}, "scale": 1,
                    "rotation": 1, "priority": 1, "currentModeId": self.mode,
                    "modes": [{"id": "1", "name": "1280x720@60"}, {"id": "2", "name": "1920x1080@60"}]}]})
            if "output.DP-1.mode.1920x1080@60" in args:
                self.mode = "2"
            elif "output.DP-1.mode.1280x720@60" in args:
                self.mode = "1"
            return ""
        if args[0] == "kwriteconfig6":
            path, value = Path(args[2]), args[-1]
            keep = [] if "--delete" in args else [f"Image={value}"]
            path.write_text("\n".join(["[Greeter][Wallpaper][org.kde.image][General]", *keep]) + "\n")
            return ""
        if "evaluateScript" in args:
            script = args[-1]
            if "JSON.stringify(screenCount)" in script:
                return json.dumps({"data": [json.dumps(len(self.walls))]})
            if "var DATA = " in script:
                data = json.loads(script.split("var DATA = ", 1)[1].split(";\n", 1)[0])
                self.panels = data
                return json.dumps({"data": ["[]"]})
            return json.dumps({"data": [json.dumps(self.panels if "panels()" in script else [])]})
        if "setWallpaper" in args:
            self.walls[int(args[-1])] = args[-2]
            return ""
        if "wallpaper" in args:
            image = self.walls[int(args[-1])]
            return json.dumps({"data": [{"wallpaperPlugin": {"data": "org.kde.image"}, "DynamicMode": {"data": 0},
                                         "Image": {"data": image}}]})
        return ""


class LiveTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        (self.root / "config").mkdir()
        self.session = Session()
        self.destination = Destination(self.root / "config", self.root / "data", self.root / "state",
                                       run=self.session.run)
        context = self.destination.live_context
        context.settle = 0
        context.login_config = self.root / "plasmalogin.conf"
        context.user_plasmoids = self.root / "plasmoids"
        context.helper = lambda mode: True
        context.authorize = self.authorize
        self.destination.identity = lambda: IDENTITY.copy()
        self.destination.qt = lambda: {"screens": 3}

    def authorize(self, mode, header, payload=b""):
        self.assertEqual(mode, "login")
        package_bridge.install_login({"version": 1, **header}, io.BytesIO(payload),
                                     self.destination.live_context.login_config, self.root / "lib" / "login")

    def preset(self, preferences, resources=None):
        env = Environment("arch", "x86_64", "KDE", "wayland", "pessoa", "/home/pessoa", {}, "6.8.3")
        inventory = Inventory(env, preferences, resources=resources or {})
        return services.review(inventory, Selection(frozenset(preferences), frozenset()))

    def cycle(self, preset):
        keys = profiles.flatten_modules(preset)
        plan = application.plan(self.destination, preset, keys)
        approved = frozenset(item.key for item in plan.items if item.status == "decisão")
        report = application.execute(self.destination, plan, approved)
        self.assertEqual({item.status for item in report.items}, {"concluído"}, report)
        again = application.plan(self.destination, preset, keys)
        self.assertEqual({item.status for item in again.items}, {"já conforme"}, again)
        recovery = application.recovery(self.destination, self.destination.backups.list()[0])
        self.assertFalse(recovery.conflicts, recovery)
        restored = application.restore(self.destination, recovery,
                                       frozenset(i.key for i in recovery.items if i.status == "decisão"))
        self.assertEqual({item.status for item in restored.items}, {"concluído"}, restored)

    def test_session_areas_apply_repeat_and_restore(self):
        original = json.loads(json.dumps(self.session.panels))
        self.cycle(self.preset({
            "shell:panels": structured.encode([PANEL]),
            "display:layout": structured.encode(LAYOUT),
            "audio:output": structured.encode({"device": "placa", "volume": 55, "muted": True}),
            "windows:rules": structured.encode([{"id": "regra-1", "settings": {"wmclass": "kate", "above": "true"}}]),
        }))
        self.assertEqual(self.session.panels, original)
        self.assertEqual((self.session.mode, self.session.sink["mute"]), ("1", False))
        self.assertFalse((self.root / "config/kwinrulesrc").exists())

    def test_panels_of_missing_screens_are_left_out_instead_of_stacked(self):
        self.session.walls = [""]
        wanted = [PANEL, {**PANEL, "screen": 1}]
        preset = self.preset({"shell:panels": structured.encode(wanted)})
        plan = application.plan(self.destination, preset, {"shell:panels"})
        self.assertIn("1 painel(is)", plan.items[0].detail)
        report = application.execute(self.destination, plan, frozenset({"shell:panels"}))
        self.assertEqual(report.items[0].status, "concluído", report)
        self.assertEqual([panel["screen"] for panel in self.session.panels], [0])
        alone = self.destination.live("shell:panels").adapt(structured.encode([{**PANEL, "screen": 2}]))
        self.assertEqual([panel["screen"] for panel in json.loads(alone[0])], [0])

    def test_window_rules_keep_rules_of_destination(self):
        rules = self.root / "config/kwinrulesrc"
        rules.write_text("[General]\ncount=1\nrules=local\n\n[local]\nwmclass=konsole\n")
        rules.chmod(0o600)
        adapter = self.destination.live("windows:rules")
        adapter.apply(structured.encode([{"id": "nova", "settings": {"wmclass": "kate"}}]), {})
        self.assertIn("rules=local,nova", rules.read_text())
        self.assertIn("[local]", rules.read_text())

    def test_window_rules_read_the_order_key_written_by_kwin(self):
        rules = self.root / "config/kwinrulesrc"
        rules.write_text("[General]\nOrder=nova\n\n[nova]\nwmclass=kate\n")
        rules.chmod(0o600)
        self.assertIn('"wmclass":"kate"', self.destination.live("windows:rules").capture())

    def test_images_replicate_on_every_screen_and_reach_lock_and_login(self):
        data, media_type = clean_image(png(0xff3366))
        digest = sha256(data).hexdigest()
        resources = {digest: {"media_type": media_type, "base64": __import__("base64").b64encode(data).decode()}}
        preset = self.preset({"wallpaper": digest, "login:screen": digest, "login:lock_wallpaper": digest},
                             resources)
        keys = profiles.flatten_modules(preset)
        plan = application.plan(self.destination, preset, keys)
        report = application.execute(self.destination, plan, frozenset(keys))
        self.assertEqual({item.status for item in report.items}, {"concluído"}, report)
        self.assertEqual(len(set(self.session.walls)), 1)
        self.assertTrue(self.session.walls[0].endswith(digest + ".png"))
        login = self.root / "plasmalogin.conf"
        self.assertIn(f"login/{digest}.png", login.read_text())
        recovery = application.recovery(self.destination, self.destination.backups.list()[0])
        restored = application.restore(self.destination, recovery, frozenset(i.key for i in recovery.items))
        self.assertEqual({item.status for item in restored.items}, {"concluído"}, restored)
        self.assertEqual(self.session.walls, ["", "", ""])
        self.assertFalse(login.exists())

    def test_personal_images_travel_inside_the_preset(self):
        picture = self.root / "foto.png"
        picture.write_bytes(png(0x112233))
        (self.root / "config/kscreenlockerrc").write_text(
            f"[Greeter][Wallpaper][org.kde.image][General]\nImage={picture.as_uri()}\n")
        (self.root / "config/kscreenlockerrc").chmod(0o600)
        context = self.destination.live_context
        context.home = self.root
        self.assertIn(self.destination.live("login:lock_wallpaper").capture(), context.resources)
        self.session.walls = [picture.as_uri()] * 3
        value, assets = adapters.wallpaper(self.session.run, 3, self.root / "do-sistema")
        self.assertEqual(set(assets), {value})

    def test_missing_devices_and_outputs_block(self):
        preset = self.preset({
            "audio:output": structured.encode({"device": "ausente", "volume": 10, "muted": False}),
            "display:layout": structured.encode([{**LAYOUT[0], "name": "HDMI-9"}]),
        })
        plan = application.plan(self.destination, preset, profiles.flatten_modules(preset))
        self.assertEqual({item.status for item in plan.items}, {"bloqueado"})

    def test_hostile_values_are_rejected(self):
        hostile = [
            ("shell", "panels", [{**PANEL, "location": "top\";evil()//"}]),
            ("shell", "panels", [{**PANEL, "widgets": [{"type": "com.evil.widget", "settings": {}}]}]),
            ("shell", "panels", [{**PANEL, "widgets": [{"type": "org.kde.plasma.icontasks",
                                                        "settings": {"launchers": "file:///tmp/x"}}]}]),
            ("windows", "rules", [{"id": "a", "settings": {"Exec": "rm"}}]),
            ("display", "layout", [{**LAYOUT[0], "name": "DP-1 --evil"}]),
            ("audio", "output", {"device": "placa", "volume": 150, "muted": False}),
        ]
        for module, key, value in hostile:
            with self.assertRaises(Invalid, msg=value):
                validate_field(module, key, structured.encode(value))

    def test_login_helper_refuses_arbitrary_content_and_paths(self):
        config, state = self.root / "plasmalogin.conf", self.root / "lib" / "login"
        for header, payload in (
            ({"action": "set", "sha256": sha256(b"texto").hexdigest(), "size": 5}, b"texto"),
            ({"action": "set", "sha256": "0" * 64, "size": 3}, b"abc"),
            ({"action": "set", "sha256": "0" * 64, "size": 0, "path": "/etc/passwd"}, b""),
        ):
            with self.assertRaises(package_bridge.Refused):
                package_bridge.install_login({"version": 1, **header}, io.BytesIO(payload), config, state)
        self.assertFalse(config.exists())


if __name__ == "__main__":
    unittest.main()


class LargeImageTests(unittest.TestCase):
    def test_large_photo_becomes_clean_jpeg_and_preset_accepts_it(self):
        import random
        random.seed(1)
        side = 1600
        noise = QImage(random.randbytes(side * side * 4), side, side, side * 4, QImage.Format.Format_RGB32)
        out = QBuffer()
        out.open(QIODevice.OpenModeFlag.WriteOnly)
        noise.save(out, "PNG")
        data, media_type = clean_image(bytes(out.data()))
        self.assertEqual(media_type, "image/jpeg")
        digest = sha256(data).hexdigest()
        env = Environment("arch", "x86_64", "KDE", "wayland", "pessoa", "/home/pessoa", {}, "6.8.3")
        inventory = Inventory(env, {"wallpaper": digest}, resources={
            digest: {"media_type": media_type, "base64": __import__("base64").b64encode(data).decode()}})
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "preset.json"
            storage.export(path, services.review(inventory, Selection(frozenset({"wallpaper"}), frozenset())))
            self.assertEqual(set(storage.load(path)["resources"]), {digest})


class GuiTests(unittest.TestCase):
    def test_new_areas_are_listed_reviewed_and_reimported(self):
        from PySide6.QtCore import Qt
        from PySide6.QtWidgets import QApplication
        from configurador_linux.gui import Window

        app = QApplication.instance() or QApplication([])
        data, media_type = clean_image(png(0x225588))
        digest = sha256(data).hexdigest()
        env = Environment("arch", "x86_64", "KDE", "wayland", "pessoa", "/home/pessoa", {}, "6.8.3")
        inventory = Inventory(env, {"shell:panels": structured.encode([PANEL]), "login:screen": digest},
                              resources={digest: {"media_type": media_type,
                                                  "base64": __import__("base64").b64encode(data).decode()}})
        with tempfile.TemporaryDirectory() as folder:
            window = Window(discover=lambda *_: inventory,
                            destination=Destination(Path(folder), Path(folder) / "d", Path(folder) / "s"))
            try:
                while window.task:
                    app.processEvents()
                for item in window.items():
                    item.setCheckState(0, Qt.CheckState.Checked)
                window.review()
                self.assertEqual(set(profiles.flatten_modules(window.preset)), {"shell:panels", "login:screen"})
                self.assertEqual(set(window.preset["resources"]), {digest})
                window.show_import(window.preset)
                self.assertEqual(window.apply_items.topLevelItemCount(), 2)
                self.assertFalse(window.asset_preview.pixmap().isNull())
            finally:
                window.close()


class SidebarTests(unittest.TestCase):
    def test_menu_collapses_to_icons_and_expands_again(self):
        from PySide6.QtWidgets import QApplication
        from configurador_linux.home import COLLAPSED, EXPANDED, Sidebar

        app = QApplication.instance() or QApplication([])
        sidebar = Sidebar()
        button = sidebar.entry("Histórico Git…", "view-history",
                               sidebar.style().StandardPixmap.SP_BrowserReload, lambda: None, "Ver versões")
        for width, text in ((COLLAPSED, ""), (EXPANDED, "Histórico Git…")):
            sidebar.toggle.click()
            while sidebar.animation.state() == sidebar.animation.State.Running:
                app.processEvents()
            self.assertEqual((sidebar.width(), button.text()), (width, text))
            self.assertFalse(button.icon().isNull())


class LoadingTests(unittest.TestCase):
    def test_loading_screen_follows_the_diagnosis_and_gives_way_to_home(self):
        from PySide6.QtWidgets import QApplication
        from configurador_linux.gui import Window

        app = QApplication.instance() or QApplication([])
        env = Environment("arch", "x86_64", "KDE", "wayland", "pessoa", "/home/pessoa", {}, "6.8.3")
        release = __import__("threading").Event()

        def discover(*_, progress=None):
            progress(5)
            release.wait(10)
            return Inventory(env)

        with tempfile.TemporaryDirectory() as folder:
            window = Window(discover=discover,
                            destination=Destination(Path(folder), Path(folder) / "d", Path(folder) / "s"))
            try:
                while "Monitores" not in window.loading.current.text():
                    app.processEvents()
                self.assertIs(window.pages.currentWidget(), window.loading)
                self.assertTrue(window.loading.rows[4].text().startswith("✓"))
                release.set()
                while window.task:
                    app.processEvents()
                # A mensagem de pronto permanece antes de dar lugar à tela inicial.
                self.assertIs(window.pages.currentWidget(), window.loading)
                self.assertEqual(window.loading.title.text(), "Diagnóstico pronto")
                deadline = time.monotonic() + 10
                while window.pages.currentIndex() != 0 and time.monotonic() < deadline:
                    app.processEvents()
                    time.sleep(0.01)
                self.assertEqual(window.pages.currentIndex(), 0)
            finally:
                release.set()
                window.close()


class GalleryTests(unittest.TestCase):
    def test_gallery_describes_presets_and_opens_the_preview(self):
        from PySide6.QtWidgets import QApplication
        from configurador_linux import gallery
        from configurador_linux.gui import Window

        app = QApplication.instance() or QApplication([])
        data, media_type = clean_image(png(0x225588))
        digest = sha256(data).hexdigest()
        env = Environment("arch", "x86_64", "KDE", "wayland", "pessoa", "/home/pessoa", {}, "6.8.3")
        inventory = Inventory(env, {"wallpaper": digest, "shell:panels": structured.encode([PANEL])},
                              resources={digest: {"media_type": media_type,
                                                  "base64": __import__("base64").b64encode(data).decode()}})
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            storage.export(root / "meu-tema.json", services.review(
                inventory, Selection(frozenset(inventory.preferences), frozenset())))
            (root / "ruim.json").write_text("{}")
            window = Window(discover=lambda *_: Inventory(env),
                            destination=Destination(root / "c", root / "d", root / "s"))
            try:
                deadline = time.monotonic() + 10
                while window.pages.currentIndex() != 0 and time.monotonic() < deadline:
                    app.processEvents()
                self.assertTrue(window.sidebar.advanced_group.isHidden())
                window.sidebar.advanced_button.click()
                self.assertFalse(window.sidebar.advanced_group.isHidden())
                window.open_gallery(root)
                self.assertFalse(window.busy.isHidden())
                while window.task:
                    app.processEvents()
                self.assertIs(window.pages.currentWidget(), window.gallery)
                while not window.busy.isHidden() and time.monotonic() < deadline + 10:
                    app.processEvents()
                self.assertEqual(window.busy.bar.value(), window.busy.bar.maximum())
                self.assertTrue(window.busy.isHidden())
                good, bad = gallery.load(root)
                self.assertIn("1 painel(is) com 2 widget(s)", good.lines)
                self.assertEqual((good.preview.width(), good.preview.height()), (gallery.WIDTH, gallery.HEIGHT))
                self.assertTrue(bad.error)
                # Adicionar copia para a pasta do usuário, numera repetidos e recusa arquivo inválido.
                for source in (root / "meu-tema.json", root / "meu-tema.json", root / "ruim.json"):
                    window.open_gallery(root, source)
                    while window.task:
                        app.processEvents()
                own = window.destination.presets
                self.assertEqual(sorted(path.name for path in own.iterdir()),
                                 ["meu-tema1.json", "meu-tema2.json"])
                self.assertIn("não foi adicionado", window.gallery.banner.text())
                self.assertEqual(len(window.gallery.cards), 4)
                window.gallery.use(good.resolved)
                self.assertEqual(window.pages.currentIndex(), window.apply_index)
                # Atualizar parte da galeria; de pasta somente leitura, trabalha numa cópia.
                window.update_from_gallery(good.path)
                while window.task:
                    app.processEvents()
                self.assertEqual(window.update_target[0], good.path)
                with patch("configurador_linux.gui.os.access", return_value=False):
                    window.update_from_gallery(good.path)
                while window.task:
                    app.processEvents()
                self.assertEqual(window.update_target[0].parent, window.destination.presets)
                self.assertEqual(window.pages.currentIndex(), 1)
            finally:
                window.close()


class SelectionTests(unittest.TestCase):
    def test_sections_and_select_all_respect_the_filter(self):
        from PySide6.QtCore import Qt
        from PySide6.QtWidgets import QApplication, QTreeWidgetItem
        from configurador_linux.selection import SelectionTree

        QApplication.instance() or QApplication([])
        checked, unchecked = Qt.CheckState.Checked, Qt.CheckState.Unchecked
        tree = SelectionTree()
        for title, count in (("Grande", 5), ("Pequena", 2)):
            for index in range(count):
                item = QTreeWidgetItem([f"{title} {index}"])
                item.setCheckState(0, unchecked)
                tree.add(title, item)
        tree.refresh()
        big, small = tree.sections["Grande"], tree.sections["Pequena"]
        self.assertIsNotNone(big.data(0, Qt.ItemDataRole.CheckStateRole))
        self.assertIsNotNone(small.data(0, Qt.ItemDataRole.CheckStateRole))
        big.setCheckState(0, checked)
        self.assertEqual([i.checkState(0) for i in tree.entries()], [checked] * 5 + [unchecked] * 2)
        self.assertEqual(tree.master.checkState(), Qt.CheckState.PartiallyChecked)
        tree.master.click()
        self.assertEqual({i.checkState(0) for i in tree.entries()}, {checked})
        tree.master.click()
        self.assertEqual({i.checkState(0) for i in tree.entries()}, {unchecked})
        tree.filter("pequena")
        tree.master.click()
        self.assertEqual([i.checkState(0) for i in tree.entries()], [unchecked] * 5 + [checked] * 2)


class ExportTests(unittest.TestCase):
    def test_typed_name_names_the_file_and_the_result_is_announced(self):
        from unittest.mock import patch
        from PySide6.QtCore import Qt
        from PySide6.QtWidgets import QApplication, QFileDialog
        from configurador_linux.gui import Window

        app = QApplication.instance() or QApplication([])
        env = Environment("arch", "x86_64", "KDE", "wayland", "pessoa", "/home/pessoa", {}, "6.8.3")
        inventory = Inventory(env, {"shell:panels": structured.encode([PANEL])})
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            window = Window(discover=lambda *_: inventory,
                            destination=Destination(root / "c", root / "d", root / "s"))

            def wait():
                deadline = time.monotonic() + 10
                while (window.task or window.pages.currentWidget() is window.loading) \
                        and time.monotonic() < deadline:
                    app.processEvents()
                    time.sleep(0.01)

            def export():
                suggested = []
                with patch.object(QFileDialog, "getSaveFileName",
                                  side_effect=lambda *a, **k: (suggested.append(a[2]) or a[2].replace(
                                      str(Path.home()), str(root)), "")):
                    window.save_as()
                wait()
                return suggested

            try:
                wait()
                next(iter(window.items())).setCheckState(0, Qt.CheckState.Checked)
                window.review()
                # O nome é digitado depois da revisão e precisa valer mesmo assim.
                window.profile_name.setText("Meu Laboratório")
                window.consent.setChecked(True)
                self.assertTrue(export()[0].endswith("Meu Laboratório.json"))
                saved = storage.load(root / "Meu Laboratório.json")
                self.assertEqual(saved["profile"], "Meu-Laboratorio")
                self.assertEqual(window.pages.currentIndex(), 0)
                self.assertIn("Preset salvo em", window.home_banner.text())
                first = (root / "Meu Laboratório.json").read_bytes()
                for number in (1, 2):  # nomes repetidos ganham número e nada é sobrescrito
                    window.review()
                    window.profile_name.setText("Meu Laboratório")
                    window.consent.setChecked(True)
                    export()
                    saved = storage.load(root / f"Meu Laboratório{number}.json")
                    self.assertEqual(saved["profile"], f"Meu-Laboratorio{number}")
                    self.assertIn("já existia", window.home_banner.text())
                self.assertEqual((root / "Meu Laboratório.json").read_bytes(), first)
                window.review()
                window.profile_name.setText("barra/no/nome")
                window.consent.setChecked(True)
                window.save_as()
                self.assertIn("não foi salvo", window.review_banner.text())
            finally:
                window.close()


class BannerTests(unittest.TestCase):
    def test_notice_closes_by_button_or_after_a_while(self):
        from PySide6.QtWidgets import QApplication
        from configurador_linux.home import NOTICE_MS, Banner

        app = QApplication.instance() or QApplication([])
        self.assertTrue(10_000 <= NOTICE_MS <= 15_000)
        banner = Banner()
        banner.announce("Salvo")
        self.assertTrue(banner.timer.isActive())
        banner.close_button.click()
        self.assertTrue(banner.isHidden())
        self.assertFalse(banner.timer.isActive())
        banner.timer.setInterval(20)
        banner.announce("Salvo")
        deadline = time.monotonic() + 5
        while not banner.isHidden() and time.monotonic() < deadline:
            app.processEvents()
            time.sleep(0.01)
        self.assertTrue(banner.isHidden())


class ProgramSelectionTests(unittest.TestCase):
    def test_only_explicit_programs_come_marked_and_apply_screen_marks_in_bulk(self):
        from PySide6.QtCore import Qt
        from PySide6.QtWidgets import QApplication
        from configurador_linux.core import Package
        from configurador_linux.gui import Window

        app = QApplication.instance() or QApplication([])
        env = Environment("arch", "x86_64", "KDE", "wayland", "pessoa", "/home/pessoa", {}, "6.8.3")
        inventory = Inventory(env, {"shell:panels": structured.encode([PANEL])},
                              packages={name: Package(name, "1-1", "repository", "extra")
                                        for name in ("editor", "biblioteca")},
                              explicit={"editor"})
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            window = Window(discover=lambda *_: inventory,
                            destination=Destination(root / "c", root / "d", root / "s"))
            try:
                while window.task:
                    app.processEvents()
                items = {item.data(0, 0x100)[1]: item for item in window.items()}
                checked = Qt.CheckState.Checked
                self.assertEqual([k for k, v in items.items() if v.checkState(0) == checked], ["editor"])
                self.assertTrue(items["biblioteca"].isHidden())
                window.tree.master.click()  # marca só o que está à vista
                self.assertNotEqual(items["biblioteca"].checkState(0), checked)
                window.tree.dependencies.setChecked(True)
                self.assertFalse(items["biblioteca"].isHidden())
                window.review()
                window.show_import(window.preset)
                window.apply_masters[1].click()
                marked = window.checked(window.apply_items)
                self.assertTrue(marked and all(isinstance(key, (tuple, list)) for key in marked))
            finally:
                window.close()
