"""Aplicação e recuperação com destino simulado e arquivos privados temporários."""

from dataclasses import replace
from hashlib import sha256
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from configurador_linux import application, local_state
from configurador_linux.kde_apply import Destination, Wallpaper
from configurador_linux.security import Invalid


SOURCE = {"distribution": "arch", "architecture": "x86_64", "desktop": "KDE",
          "session": "wayland", "plasma": "6.8.3"}


def preset(**prefs):
    return {"schema_version": 1, "environment": SOURCE.copy(), "modules": {"kde": prefs},
            "programs": [], "resources": {}}


class FakeDestination:
    def __init__(self, folder):
        self.backups = local_state.Backups(folder / "backups")
        self.path = folder / "kdeglobals"
        self.writes = []
        self.allowed = {"Light", "Dark"}
        self.profile = {**SOURCE, "distribution": "cachyos", "home": "/home/new", "uid": 2000}
        self.wall = Wallpaper("file:///usr/share/wallpapers/test.png", "antes", "digest-original")

    def identity(self):
        return self.profile.copy()

    def qt(self):
        return {}

    def globals(self):
        return local_state.read(self.path)

    def sections(self, requested, qt):
        file = self.globals()
        effective = {"colors": "Light", "icons": "breeze"}
        if file:
            effective.update(line.split("=", 1) for line in file.data.decode().splitlines())
        return ({k: effective[k] for k in requested},
                {k: "Ausente" for k, v in requested.items() if k == "colors" and v not in self.allowed})

    def write_globals(self, before, requested):
        values = dict(line.split("=", 1) for line in before.data.decode().splitlines()) if before else {}
        values.update(requested)
        after = local_state.File("".join(f"{k}={v}\n" for k, v in values.items()).encode(), 0o600)
        self.restore_globals(before, after)
        return after

    def restore_globals(self, before, after):
        self.writes.append((before, after))
        local_state.replace(self.path, before, after)

    def plasma_file(self):
        return None

    def wallpaper(self, qt):
        return self.wall

    def image_digest(self, image):
        return "digest-original" if image else None

    def set_wallpaper(self, expected, file, image, digest):
        assert self.wall == expected and self.image_digest(image) == digest
        self.wall = Wallpaper(image, "depois", digest)


class ApplicationTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.dest = FakeDestination(Path(temporary.name))

    @staticmethod
    def state(report):
        return {item.key: item.status for item in report.items}

    def test_plan_is_readonly_preserve_selection_then_apply_and_repeat(self):
        local_state.replace(self.dest.path, None, local_state.File(b"icons=pessoal\noutro=origem\n", 0o644))
        doc = preset(colors="Dark", icons="breeze-dark")
        preview = application.plan(self.dest, doc, {"colors"})
        self.assertEqual(self.state(preview), {"colors": "decisão", "icons": "ignorado"})
        self.assertFalse(self.dest.backups.root.exists())
        self.assertIn("Distribuição diferente", preview.warnings[0])
        self.assertIsNone(application.execute(self.dest, preview, set()).backup)
        with self.assertRaises(Invalid):
            application.execute(self.dest, preview, {"icons"})
        result = application.execute(self.dest, preview, {"colors"})
        self.assertEqual(self.state(result), {"colors": "concluído", "icons": "ignorado"})
        backup = Path(result.backup)
        self.assertEqual(backup.stat().st_mode & 0o777, 0o600)
        self.assertEqual(backup.parent.stat().st_mode & 0o777, 0o700)
        self.assertIn(b"icons=pessoal\noutro=origem\n", self.dest.globals().data)
        again = application.plan(self.dest, doc, {"colors"})
        self.assertEqual(self.state(again)["colors"], "já conforme")
        self.assertIsNone(application.execute(self.dest, again, set()).backup)
        self.assertEqual(len(self.dest.writes), 1)

    def test_stale_file_or_dependency_blocks_before_writing(self):
        doc = preset(colors="Dark")
        preview = application.plan(self.dest, doc, {"colors"})
        self.dest.allowed.remove("Dark")
        self.assertEqual(self.state(application.plan(self.dest, doc, {"colors"}))["colors"], "bloqueado")
        report = application.execute(self.dest, preview, {"colors"})
        self.assertIn("nova prévia", report.warning)
        self.assertIsNone(report.backup)
        self.dest.allowed.add("Dark")
        local_state.replace(self.dest.path, None, local_state.File(b"outro=valor\n", 0o600))
        report = application.execute(self.dest, preview, {"colors"})
        self.assertEqual(self.state(report)["colors"], "bloqueado")
        self.assertFalse(self.dest.writes)

    def test_backup_failure_blocks_application(self):
        preview = application.plan(self.dest, preset(colors="Dark"), {"colors"})
        with patch.object(self.dest.backups, "save", side_effect=OSError):
            result = application.execute(self.dest, preview, {"colors"})
        self.assertEqual(self.state(result)["colors"], "bloqueado")
        self.assertFalse(self.dest.writes)

    def test_conflicting_restore_requires_explicit_choice_and_backs_up_later_edit(self):
        preview = application.plan(self.dest, preset(colors="Dark"), {"colors"})
        report = application.execute(self.dest, preview, {"colors"})
        path = Path(report.backup)
        self.assertIsNone(self.dest.backups.get(path.stem)["entries"]["kdeglobals"]["before"])
        later = local_state.File(b"colors=Dark\noutro=posterior\n", 0o600)
        local_state.replace(self.dest.path, self.dest.globals(), later)
        recovery = application.recovery(self.dest, path.stem)
        self.assertIn("kdeglobals", recovery.conflicts)
        result = application.restore(self.dest, recovery, {"kdeglobals"})
        self.assertEqual(self.state(result)["kdeglobals"], "bloqueado")
        self.assertEqual(self.dest.globals(), later)
        result = application.restore(self.dest, recovery, {"kdeglobals"}, True)
        self.assertEqual(self.state(result)["kdeglobals"], "concluído")
        self.assertIsNone(self.dest.globals())
        undo = self.dest.backups.get(Path(result.backup).stem)["entries"]["kdeglobals"]
        self.assertEqual(local_state.unpack(undo["before"]), later)

    def test_recovery_cannot_reuse_an_older_preview(self):
        preview = application.plan(self.dest, preset(colors="Dark"), {"colors"})
        report = application.execute(self.dest, preview, {"colors"})
        recovery = application.recovery(self.dest, Path(report.backup).stem)
        path = self.dest.path
        file = self.dest.globals()
        local_state.replace(path, file, replace(file, data=file.data + b"outro=novo\n"))
        report = application.restore(self.dest, recovery, {"kdeglobals"}, True)
        self.assertEqual(self.state(report)["kdeglobals"], "bloqueado")

    def test_unconfirmed_write_keeps_recovery_available_but_requires_decision(self):
        preview = application.plan(self.dest, preset(colors="Dark"), {"colors"})
        real_write = self.dest.write_globals

        def interrupted(before, requested):
            real_write(before, requested)
            raise Invalid("Resultado não confirmado.")

        with patch.object(self.dest, "write_globals", side_effect=interrupted):
            report = application.execute(self.dest, preview, {"colors"})
        self.assertEqual(self.state(report)["colors"], "falhou")
        recover = application.recovery(self.dest, Path(report.backup).stem)
        self.assertIn("kdeglobals", recover.conflicts)

    def test_destination_and_backup_do_not_follow_symlinks(self):
        other = self.dest.path.with_name("other")
        other.write_text("colors=Light\n")
        self.dest.path.symlink_to(other)
        self.assertEqual(self.state(application.plan(self.dest, preset(colors="Dark"), {"colors"}))["colors"],
                         "bloqueado")
        self.dest.backups.root.symlink_to(other.parent, target_is_directory=True)
        with self.assertRaises(OSError), self.dest.backups.lock():
            self.fail("Seguiu link simbólico")

    def test_wallpaper_default_is_idempotent_and_restores_reference(self):
        desired = preset(wallpaper="default")
        before = self.dest.wall
        preview = application.plan(self.dest, desired, {"wallpaper"})
        result = application.execute(self.dest, preview, {"wallpaper"})
        self.assertEqual(self.state(result)["wallpaper"], "concluído")
        self.assertEqual(self.state(application.plan(self.dest, desired, {"wallpaper"}))["wallpaper"],
                         "já conforme")
        recovery = application.recovery(self.dest, Path(result.backup).stem)
        self.assertFalse(recovery.conflicts)
        self.assertEqual(self.state(application.restore(self.dest, recovery, {"wallpaper"}))["wallpaper"],
                         "concluído")
        self.assertEqual((self.dest.wall.image, self.dest.wall.digest), (before.image, before.digest))

    def test_wallpaper_resource_cannot_escape_or_replace(self):
        dest = Destination(data=self.dest.path.parent)
        with self.assertRaises(Invalid):
            dest.image_path("file:///usr/share/wallpapers/../../etc/passwd")
        with self.assertRaises(Invalid):
            dest.image_path("https://example.invalid/abc")
        image = b"test"
        digest = sha256(image).hexdigest()
        first = dest.install_image(digest, image)
        self.assertEqual(dest.install_image(digest, image), first)
        with self.assertRaises(Invalid):
            dest.install_image(digest, b"different")
