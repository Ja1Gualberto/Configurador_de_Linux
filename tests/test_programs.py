"""Transações, consentimento e arquivos sintéticos sem pacman ou root."""

import argparse
import io
import os
import subprocess
from pathlib import Path
import tempfile
import sys
import tarfile
import unittest
from unittest.mock import Mock, patch

from PySide6.QtWidgets import QApplication

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from configurador_linux import cli
from configurador_linux import package_bridge as bridge, programs
from configurador_linux.core import Environment, Inventory
from configurador_linux.gui import Window
from configurador_linux.security import Invalid


ENV = {"distribution": "arch", "architecture": "x86_64", "desktop": "KDE",
       "session": "wayland", "plasma": "6.8.3"}


def program(name, origin, repository=None):
    return {"name": name, "version": "1-1", "origin": origin, "repository": repository}


def preset(*items):
    return {"schema_version": 1, "environment": ENV, "modules": {"kde": {"icons": "breeze"}},
            "programs": list(items), "resources": {}}


def archive(name="usr/bin/demo", extra=None, metadata=b""):
    stream = io.BytesIO()
    with tarfile.open(fileobj=stream, mode="w") as tar:
        pkginfo = b"pkgname = demo\npkgver = 1-1\narch = x86_64\nsize = 5\n" + metadata
        info = tarfile.TarInfo(".PKGINFO")
        info.size = len(pkginfo)
        tar.addfile(info, io.BytesIO(pkginfo))
        entry = extra or tarfile.TarInfo(name)
        entry.mode = 0o755 if not extra else extra.mode
        if entry.isfile():
            entry.size = 4
        tar.addfile(entry, io.BytesIO(b"data") if entry.isfile() else None)
    stream.seek(0)
    return stream


class ProtocolTests(unittest.TestCase):
    def test_validates_exact_names_targets_and_payload(self):
        expected = (("extra", "demo", "1-1"),)
        self.assertEqual(bridge.official_request(["extra/demo"], list(expected)), (("extra/demo",), expected))
        for targets in (["--root=/tmp"], ["extra/../demo"], ["extra/o"], ["extra/demo", "extra/demo"]):
            with self.subTest(targets=targets), self.assertRaises(bridge.Refused):
                bridge.official_request(targets, expected)
        with self.assertRaises(bridge.Refused):
            bridge.read_request(io.BytesIO(b'{"version":1,"version":1}\n'))
        with self.assertRaises(bridge.Refused):
            bridge.read_request(io.BytesIO(b'{"version":true}\n'))
        self.assertEqual(bridge.read_request(io.BytesIO(b'{"version":1}\n')), {"version": 1})

    def test_compares_final_pacman_summary_with_exact_preview(self):
        expected = (("extra", "demo", "1-1"),)
        self.assertTrue(bridge.shown_packages("Packages (1) demo-1-1\n", expected))
        self.assertFalse(bridge.shown_packages("Packages (2) demo-1-1 other-1-1 [removal]\n", expected))
        self.assertFalse(bridge.shown_packages("Packages (1) demo-2-1\n", expected))
        verbose = ("Package (1)   Old Version  New Version  Net Change  Download Size\n"
                   "extra/demo                 1-1            0.2 MiB       0.05 MiB\n")
        self.assertTrue(bridge.shown_packages(verbose, expected))
        compact = "Package (1)   New Version    Net Change\n\nextra/demo    1-1              0.2 MiB\n"
        self.assertTrue(bridge.shown_packages(compact, expected))

    def test_blocks_active_paths_and_archive_tricks_without_extracting(self):
        self.assertEqual(bridge.inspect_archive(archive(), "demo", "1-1"), (("usr/bin/demo",), ()))
        for name in ("../etc/passwd", "/usr/bin/demo", "usr/bin/sudo", "usr/lib/systemd/system/evil.service",
                     "usr/share/libalpm/hooks/evil.hook", ".INSTALL", "usr/share/fonts/TTF/junk.ps1"):
            with self.subTest(name=name), self.assertRaises(bridge.Refused):
                bridge.inspect_archive(archive(name), "demo", "1-1")
        item = tarfile.TarInfo("usr/bin/demo")
        item.type = tarfile.SYMTYPE
        item.linkname = "/usr/bin/sh"
        with self.assertRaises(bridge.Refused):
            bridge.inspect_archive(archive(extra=item), "demo", "1-1")
        with self.assertRaises(bridge.Refused):
            bridge.inspect_archive(archive(metadata=b"replaces = pacman\n"), "demo", "1-1")
        with self.assertRaises(bridge.Refused):
            bridge.inspect_archive(archive(), "demo", "2-1")
        with self.assertRaises(bridge.Refused):
            bridge.inspect_archive(archive(metadata=b"depend = --ignore\n"), "demo", "1-1")

    def test_repacked_archive_uses_only_root_owned_validated_members(self):
        out = io.BytesIO()
        with tarfile.open(fileobj=out, mode="w") as clean:
            bridge.inspect_archive(archive(metadata=b"depend = glibc>=1-1\n"), "demo", "1-1", clean)
        out.seek(0)
        with tarfile.open(fileobj=out) as clean:
            self.assertEqual(clean.getnames(), [".PKGINFO", "usr/bin/demo"])
            self.assertTrue(all(entry.uid == entry.gid == 0 for entry in clean))

    def test_pacman_broker_sends_one_yes_only_for_reviewed_live_summary(self):
        expected = (("extra", "demo", "1-1"),)
        with tempfile.TemporaryDirectory() as folder:
            fake = Path(folder) / "pacman"
            received = Path(folder) / "received"
            for summary, prompt, succeeds in (
                ("Packages (1) demo-1-1", ":: Proceed with installation? [Y/n] ", True),
                ("Packages (1) demo-2-1", ":: Proceed with installation? [Y/n] ", False),
                ("", ":: Replace demo with core/other? [Y/n] ", False),
            ):
                with self.subTest(summary=summary, prompt=prompt):
                    received.unlink(missing_ok=True)
                    fake.write_text(f"#!{sys.executable}\n"
                                    "import sys,pathlib\n"
                                    f"print({summary!r}, flush=True)\n"
                                    f"print({prompt!r}, end='', flush=True)\n"
                                    f"pathlib.Path({str(received)!r}).write_text(sys.stdin.readline())\n")
                    fake.chmod(0o700)
                    with patch.object(bridge, "PACMAN", str(fake)):
                        if succeeds:
                            bridge.confirm_pacman(("-Su",), expected)
                            self.assertEqual(received.read_text(), "y\n")
                        else:
                            with self.assertRaises(bridge.Refused):
                                bridge.confirm_pacman(("-Su",), expected)
                            self.assertEqual(received.read_text(), "")


    def test_broker_takes_only_the_default_provider_and_still_compares_the_summary(self):
        expected = (("extra", "demo", "1-1"),)
        provider = ":: There are 2 providers available for libfoo:\n   1) a  2) b\n\nEnter a number (default=1): "
        proceed = ":: Proceed with installation? [Y/n] "
        group = ":: There are 2 members in group x:\nEnter a selection (default=all): "
        replace = ":: Replace demo with core/other? [Y/n] "
        cases = (((provider, provider), "Packages (1) demo-1-1", True, ["\n", "\n", "y\n"]),
                 ((provider,), "Packages (1) demo-2-1", False, ["\n", ""]),
                 ((provider, replace), "Packages (1) demo-1-1", False, ["\n", ""]),
                 ((group,), "Packages (1) demo-1-1", False, [""]),
                 (("Enter a number (default=1): ",), "Packages (1) demo-1-1", False, [""]))
        with tempfile.TemporaryDirectory() as folder:
            fake = Path(folder) / "pacman"
            received = Path(folder) / "received"
            for questions, summary, succeeds, answers in cases:
                with self.subTest(questions=questions, summary=summary):
                    received.unlink(missing_ok=True)
                    steps = [*questions, "\nresolving...\n\n" + summary + "\n" + proceed]
                    fake.write_text(f"#!{sys.executable}\n"
                                    "import sys\n"
                                    f"for text in {steps!r}:\n"
                                    "    print(text, end='', flush=True)\n"
                                    "    line = sys.stdin.readline()\n"
                                    f"    open({str(received)!r}, 'a').write(repr(line) + ' ')\n"
                                    "    if not line: sys.exit(1)\n")
                    fake.chmod(0o700)
                    with patch.object(bridge, "PACMAN", str(fake)):
                        if succeeds:
                            bridge.confirm_pacman(("-Su",), expected)
                        else:
                            with self.assertRaises(bridge.Refused):
                                bridge.confirm_pacman(("-Su",), expected)
                    self.assertEqual(received.read_text().split(), [repr(value) for value in answers])


class ServiceTests(unittest.TestCase):
    def setUp(self):
        self.dest = Mock()
        self.dest.identity.return_value = {**ENV, "distribution": "cachyos"}

    def test_plan_uses_exact_repository_and_never_treats_foreign_as_aur(self):
        items = [
            program("demo", "repository", "extra"), program("foreign", "external"),
            program("local", "repository", "cachyos-v3"), program("from-aur", "aur-user-confirmed"),
            program("present", "unknown"), program("homonym", "aur-user-confirmed"),
        ]
        read = Mock(side_effect=["present 2-1\nsystem 1-1", "extra demo 2-1\nextra homonym 1-1",
                                 "core system 2-1\nextra demo 2-1\nextra dep 1-1", "", ""])
        result = programs.make_plan(self.dest, preset(*items), {x["name"] for x in items},
                                    read, lambda _: True, lambda _: "/usr/bin/tool")
        self.assertEqual(result.targets, ("extra/demo",))
        self.assertEqual(result.upgrades, {"system"})
        self.assertEqual({x.name: x.status for x in result.items},
                         {"demo": "oficial", "foreign": "bloqueado", "local": "bloqueado",
                          "from-aur": "aur", "present": "já conforme", "homonym": "bloqueado"})
        self.assertTrue(result.warnings)
        self.assertFalse(programs.can_apply_settings(result.items, {}))

    def test_aur_metadata_disallows_dynamic_sources_and_split_outputs(self):
        src = "pkgbase = demo\npkgver = 1\npkgrel = 1\narch = any\npkgname = demo\n"
        self.assertEqual(programs.recipe_version(src, "demo"), "1-1")
        for suffix in ("pkgname = other\n", "sha256sums = SKIP\nsource = git+https://example.invalid\n",
                       "install = demo.install\n", "replaces = pacman\n"):
            with self.subTest(suffix=suffix), self.assertRaises(Invalid):
                programs.recipe_version(src + suffix, "demo")

    def test_a_shadowed_repository_target_is_not_silently_substituted(self):
        read = Mock(side_effect=["installed 1-1", "cachyos-extra-v3 demo 1-2\nextra demo 1-1"])
        result = programs.make_plan(self.dest, preset(program("demo", "repository", "extra")),
                                    {"demo"}, read, lambda _: True)
        self.assertEqual(result.items[0].status, "bloqueado")
        self.assertIn("cachyos-extra-v3", result.items[0].detail)
        self.assertFalse(result.targets)
        self.assertEqual(read.call_count, 2)

    def test_large_selections_are_split_and_a_bad_package_does_not_block_the_batch(self):
        names = [f"p{index:03}" for index in range(450)]
        catalog = "\n".join(f"extra {name} 1-1" for name in names)
        done = set()

        def run(*args, **_):
            if args[1] == "-Q":
                return "\n".join(["base 1-1", *(f"{name} 1-1" for name in sorted(done))])
            if args[1] == "-Sl":
                return catalog
            if args[1] in ("-Qi", "-Si"):
                return ""
            targets = [value.split("/")[1] for value in args if value.startswith("extra/")]
            if "p007" in targets:  # conflito que impede o pacman de resolver o conjunto
                raise Invalid("conflito")
            return "\n".join(f"extra {name} 1-1" for name in targets)

        doc = preset(*(program(name, "repository", "extra") for name in names))
        sizes = []
        while True:
            plan = programs.make_plan(self.dest, doc, set(names), run, lambda _: True)
            if not plan.targets:
                break
            sizes.append(len(plan.targets))
            done.update(target.split("/")[1] for target in plan.targets)
            statuses = {item.name: item.status for item in plan.items}
            self.assertEqual(statuses["p007"], "bloqueado")
        self.assertEqual(sum(sizes), 449)
        self.assertTrue(all(size <= programs.BATCH for size in sizes) and len(sizes) >= 3, sizes)

    def test_a_conflicting_program_is_blocked_and_the_rest_is_installed(self):
        def info(name, provides="None", conflicts="None"):
            return (f"Name            : {name}\nVersion         : 1-1\nProvides        : {provides}\n"
                    f"Conflicts With  : {conflicts}\n")

        def run(*args, **_):
            if args[1] == "-Q":
                return "kde-settings 1-1"
            if args[1] == "-Sl":
                return "extra demo 1-1\nextra gnome-settings 1-1\nextra outro 1-1"
            if args[1] == "-Qi":
                return info("kde-settings", "desktop-settings", "desktop-settings")
            if args[1] == "-Si":
                return "\n".join(info(t.split("/")[1], "desktop-settings", "desktop-settings")
                                 if t.endswith("gnome-settings") else info(t.split("/")[1], conflicts="ausente")
                                 for t in args[2:])
            return "\n".join(f"extra {t.split('/')[1]} 1-1" for t in args if t.startswith("extra/"))

        names = ("demo", "gnome-settings", "outro")
        plan = programs.make_plan(self.dest, preset(*(program(n, "repository", "extra") for n in names)),
                                  set(names), run, lambda _: True)
        self.assertEqual(plan.targets, ("extra/demo", "extra/outro"))
        blocked = [item for item in plan.items if item.status == "bloqueado"]
        self.assertEqual([item.name for item in blocked], ["gnome-settings"])
        self.assertIn("kde-settings", blocked[0].detail)

    def test_refusal_retains_partial_report_and_blocks_preferences(self):
        plan = programs.Plan((programs.Program("demo", "oficial", ""),), ("extra/demo",),
                             (("extra", "demo", "1-1"), ("extra", "dep", "1-1")), frozenset(), ())
        auth = Mock(side_effect=Invalid("Cancelado"))
        rows, warning = programs.install_official(plan, auth, Mock(return_value="demo 1-1"))
        self.assertEqual({row.name: row.status for row in rows}, {"demo": "concluído", "dep": "falhou"})
        self.assertEqual(warning, "Cancelado")
        self.assertFalse(programs.can_apply_settings(rows, {"pacman": warning}))
        self.assertTrue(programs.can_apply_settings(rows[:1], {}))
        auth.assert_called_once()

    def test_build_as_root_is_refused_before_any_process(self):
        call = Mock()
        with patch.object(os, "geteuid", return_value=0), self.assertRaises(Invalid):
            programs.build_recipe(programs.Recipe("demo", "a" * 40, "1-1", ()), call)
        call.assert_not_called()

    def test_dependency_is_rechecked_before_touching_preferences(self):
        records = (programs.Program("demo", "concluído", "", version="1-1"),)
        with self.assertRaises(Invalid):
            programs.require_installed(records, Mock(return_value="demo 2-1"))
        programs.require_installed(records, Mock(return_value="demo 1-1"))


class MirrorTests(unittest.TestCase):
    def test_fixed_commands_replace_the_list_and_failures_keep_the_old_one(self):
        with tempfile.TemporaryDirectory() as folder:
            mirrors = Path(folder)
            current = mirrors / "mirrorlist"
            current.write_text("Server = https://antigo\n")

            def run(output, fail=False):
                def call(args, **_):
                    self.assertEqual(args[0], bridge.REFLECTOR)
                    Path(args[-1]).write_text(output)
                    if fail:
                        raise subprocess.CalledProcessError(1, args)
                return patch.object(bridge.subprocess, "run", side_effect=call)

            with patch.object(bridge, "MIRROR_DIR", mirrors), patch.object(bridge, "RATE_MIRRORS", "/ausente"):
                for output, fail in (("Server = https://novo\n", True), ("# vazio\n", False)):
                    with run(output, fail):
                        self.assertEqual(bridge.refresh_mirrors(), bridge.MIRRORS_FAILED)
                    self.assertEqual(current.read_text(), "Server = https://antigo\n")
                with run("Server = https://novo\n"):
                    self.assertEqual(bridge.refresh_mirrors(), "")
            self.assertEqual(current.read_text(), "Server = https://novo\n")
            self.assertEqual((mirrors / "mirrorlist.configurador-backup").read_text(), "Server = https://antigo\n")
            self.assertEqual(current.stat().st_mode & 0o777, 0o644)

    def test_mirrors_are_requested_only_when_asked_and_a_warning_is_not_a_failure(self):
        plan = programs.Plan((programs.Program("demo", "oficial", ""),), ("extra/demo",),
                             (("extra", "demo", "1-1"),), frozenset(), ())
        auth, notes = Mock(return_value=bridge.MIRRORS_FAILED), []
        _, problem = programs.install_official(plan, auth, Mock(return_value="demo 1-1"), True, notes)
        self.assertEqual((problem, notes), ("", [bridge.MIRRORS_FAILED]))
        self.assertIs(auth.call_args.args[1]["mirrors"], True)
        programs.install_official(plan, auth, Mock(return_value="demo 1-1"))
        self.assertNotIn("mirrors", auth.call_args.args[1])


class CliBatchTests(unittest.TestCase):
    def test_each_batch_asks_again_and_a_refusal_stops_the_chain(self):
        def plan(name, waiting=()):
            items = (programs.Program(name, "oficial", ""),
                     *(programs.Program(other, "próximo lote", "") for other in waiting))
            return programs.Plan(items, (f"extra/{name}",), (("extra", name, "1-1"),), frozenset(), ())

        args = argparse.Namespace(preset="p.json", pref=None, all_prefs=False, program=None,
                                  all_programs=True, allow_official=False)
        done = (programs.Program("um", "concluído", "", version="1-1"),)
        out = io.StringIO()
        with patch.object(cli.storage, "load_resolved"), patch.object(cli.profiles, "format_summary"), \
                patch.object(cli, "_select_from_resolved", return_value=((), ("um", "dois"), {})), \
                patch.object(programs, "make_plan", side_effect=[plan("um", ["dois"]), plan("dois")]), \
                patch.object(programs, "install_official", return_value=(done, "")) as install, \
                patch.object(cli, "_confirm", side_effect=[True, False]) as confirm:
            self.assertEqual(cli._cmd_apply(args, None, Mock(), io.StringIO(), out, out), 1)
        self.assertEqual(confirm.call_count, 2)
        install.assert_called_once()


class GuiTests(unittest.TestCase):
    def test_approval_checks_are_separate_and_preference_navigation_is_gated(self):
        from PySide6.QtTest import QTest

        with patch.dict(os.environ, {"QT_QPA_PLATFORM": "offscreen"}):
            app = QApplication.instance() or QApplication([])
            environment = Environment("arch", "x86_64", "KDE", "wayland", "test", "/home/test", {}, "6.8.3")
            window = Window(lambda *args: Inventory(environment))
            try:
                for _ in range(100):
                    if window.task is None:
                        break
                    QTest.qWait(20)
                self.assertIsNone(window.task)
                workflow = window.packages
                workflow.preference_keys = {"icons"}
                workflow.show_plan(programs.Plan(
                    (programs.Program("demo", "oficial", ""), programs.Program("font", "aur", "")),
                    ("extra/demo",), (("extra", "demo", "1-1"),), frozenset(), ()))
                self.assertFalse(workflow.install_official_btn.isEnabled())
                workflow.allow_official.click()
                self.assertTrue(workflow.install_official_btn.isEnabled())
                self.assertFalse(workflow.next_btn.isEnabled())
                r = programs.Recipe("font", "a" * 40, "1-1", (("PKGBUILD", 0o644, "# exemplo"),))
                workflow.show_recipe(r)
                self.assertFalse(workflow.build_btn.isEnabled())
                workflow.allow_build.click()
                self.assertTrue(workflow.build_btn.isEnabled())
                workflow.show_artifact(programs.Artifact(r, b"", "a" * 64, ("usr/share/fonts/demo",), ()))
                self.assertFalse(workflow.install_aur_btn.isEnabled())
                workflow.official_done(((programs.Program("demo", "concluído", ""),), ""))
                self.assertFalse(workflow.next_btn.isEnabled())
                workflow.aur_done((programs.Program("font", "concluído", ""), ""))
                self.assertTrue(workflow.next_btn.isEnabled())
            finally:
                window.close()
                app.processEvents()
