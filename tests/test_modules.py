"""Módulos da etapa 5 com ferramentas do KDE simuladas e diretórios temporários."""

import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from configurador_linux import application, module_adapters, profiles, references, services
from configurador_linux.core import Environment, Inventory, Selection
from configurador_linux.kde_apply import Destination
from configurador_linux.module_specs import FIELDS_BY_ID, validate_field
from configurador_linux.security import Invalid

IDENTITY = {"distribution": "arch", "architecture": "x86_64", "desktop": "KDE",
            "session": "wayland", "plasma": "6.8.3", "uid": 1000, "home": "/home/nova"}


def load(path):
    groups, group = {}, None
    if path.is_file():
        for line in path.read_text().splitlines():
            if line.startswith("["):
                group = line[1:-1]
                groups.setdefault(group, {})
            elif "=" in line:
                key, value = line.split("=", 1)
                groups[group][key] = value
    return groups


def fake_kconfig(*args, overrides=None, timeout=15):
    """Imitar kreadconfig6/kwriteconfig6 sobre um INI simples."""
    path = Path(args[args.index("--file") + 1])
    group = "][".join(args[i + 1] for i, item in enumerate(args) if item == "--group")
    key = args[args.index("--key") + 1]
    groups = load(path)
    if args[0] == "kreadconfig6":
        return groups.get(group, {}).get(key, "")
    groups.setdefault(group, {})[key] = args[-1]
    path.write_text("".join(f"[{name}]\n" + "".join(f"{k}={v}\n" for k, v in values.items())
                            for name, values in groups.items()))
    return ""


def which(name):
    return None if name == "code" else "/usr/bin/" + name


def inventory():
    env = Environment("arch", "x86_64", "KDE", "wayland", "pessoa", "/home/pessoa", {}, "6.8.3")
    return Inventory(env)


class ModuleTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.config = self.root / "config"
        self.config.mkdir()
        self.destination = Destination(self.config, self.root / "data", self.root / "state", run=fake_kconfig)
        self.destination.extended.which = which
        self.destination.extended.desktop_exists = lambda name: name != "ausente.desktop"
        self.destination.identity = lambda: IDENTITY.copy()
        self.destination.qt = dict

    def write(self, rel, text):
        path = self.config / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        path.chmod(0o600)
        return path

    def preset(self, **values):
        result = inventory()
        result.preferences = {key.replace("__", ":").replace("_dot_", "."): v for key, v in values.items()}
        return services.review(result, Selection(frozenset(result.preferences), frozenset()))

    def apply(self, preset):
        plan = application.plan(self.destination, preset, profiles.flatten_modules(preset))
        approved = frozenset(item.key for item in plan.items if item.status == "decisão")
        return plan, application.execute(self.destination, plan, approved)

    def discover(self):
        result = inventory()
        module_adapters.discover_modules(result, config_dir=self.config, run=fake_kconfig, which=which)
        return result

    def test_capture_reads_only_allowlisted_values_with_kde_formats(self):
        self.write("katerc", "[KTextEditor Document]\nIndentation Width=2\nReplaceTabsDyn=true\nShow Spaces=2\n")
        self.write("dolphinrc", "[General]\nShowFullPath=true\nToken=nao-capturar\n")
        self.write("plasmanotifyrc", "[Notifications]\nPopupTimeout=7000\n")
        self.write("mimeapps.list", "[Default Applications]\ninode/directory=org.kde.dolphin.desktop;outro.desktop;\n")
        found = self.discover().preferences
        self.assertEqual(found, {
            "apps:kate.indent_width": "2", "apps:kate.replace_tabs": "true",
            "apps:kate.show_spaces": "All", "dolphin:show_full_path": "true",
            "workspace:notification_timeout_sec": "7",
            "default_apps:file_manager": "org.kde.dolphin.desktop",
        })

    def test_apply_preserves_other_keys_repeats_without_writing_and_restores(self):
        original = "[General]\nShowFullPath=false\nOutra=manter\n"
        dolphin = self.write("dolphinrc", original)
        preset = self.preset(dolphin__show_full_path="true", apps__kate_dot_show_spaces="Trailing",
                             default_apps__browser="navegador.desktop")
        _, report = self.apply(preset)
        self.assertEqual({item.status for item in report.items}, {"concluído"}, report)
        self.assertEqual(load(dolphin)["General"], {"ShowFullPath": "true", "Outra": "manter"})
        self.assertEqual(load(self.config / "katerc")["KTextEditor Document"]["Show Spaces"], "1")
        backups = self.destination.backups.list()

        plan, _ = self.apply(preset)
        self.assertEqual({item.status for item in plan.items}, {"já conforme"})
        self.assertEqual(self.destination.backups.list(), backups)

        recovery = application.recovery(self.destination, backups[0])
        self.assertFalse(recovery.conflicts)
        report = application.restore(self.destination, recovery, {item.key for item in recovery.items})
        self.assertEqual({item.status for item in report.items}, {"concluído"})
        self.assertEqual(dolphin.read_text(), original)
        self.assertFalse((self.config / "katerc").exists())
        self.assertFalse((self.config / "mimeapps.list").exists())

    def test_missing_dependencies_block_without_writing(self):
        preset = self.preset(default_apps__browser="ausente.desktop",
                             apps__vscode_dot_extensions="ms-python.python")
        plan = application.plan(self.destination, preset, profiles.flatten_modules(preset))
        self.assertEqual({item.status for item in plan.items}, {"bloqueado"})

    def test_vscode_creates_folders_but_never_follows_links(self):
        preset = self.preset(apps__vscode_dot_tab_size="2")
        _, report = self.apply(preset)
        self.assertEqual(report.items[0].status, "concluído", report)
        settings = self.config / "Code/User/settings.json"
        self.assertEqual(json.loads(settings.read_text()), {"editor.tabSize": 2})

        settings.unlink()
        settings.parent.rmdir()
        settings.parent.parent.rmdir()
        outside = self.root / "fora"
        outside.mkdir()
        (self.config / "Code").symlink_to(outside)
        plan, _ = self.apply(preset)
        self.assertEqual(plan.items[0].status, "bloqueado")
        self.assertEqual(list(outside.iterdir()), [])

    def test_vscode_comments_are_readable_and_never_rewritten(self):
        text = '{\n  // nota\n  "editor.tabSize": 2,\n  "http": "https://exemplo.invalid//x",\n}\n'
        settings = self.write("Code/User/settings.json", text)
        self.assertEqual(self.discover().preferences, {"apps:vscode.tab_size": "2"})
        same, _ = self.apply(self.preset(apps__vscode_dot_tab_size="2"))
        self.assertEqual(same.items[0].status, "já conforme")
        plan, _ = self.apply(self.preset(apps__vscode_dot_tab_size="4"))
        self.assertEqual(plan.items[0].status, "bloqueado")
        self.assertEqual(settings.read_text(), text)

    def test_change_after_preview_blocks_writing(self):
        dolphin = self.write("dolphinrc", "[General]\nShowFullPath=false\n")
        preset = self.preset(dolphin__show_full_path="true")
        plan = application.plan(self.destination, preset, {"dolphin:show_full_path"})
        dolphin.write_text("[General]\nShowFullPath=false\nNova=1\n")
        report = application.execute(self.destination, plan, frozenset({"dolphin:show_full_path"}))
        self.assertIn("mudou", report.warning)
        self.assertIn("ShowFullPath=false", dolphin.read_text())

    def test_invalid_values_and_removed_fields_are_rejected(self):
        self.assertNotIn("input:mouse_natural_scroll", FIELDS_BY_ID)
        for module, key, value in (("workspace", "virtual_desktops", "99"), ("dolphin", "filter_bar", "sim"),
                                   ("apps", "konsole.default_profile", "../x.profile")):
            with self.assertRaises(Invalid):
                validate_field(module, key, value)

    def test_profile_removes_inherited_module_item(self):
        base = self.preset(dolphin__filter_bar="true", dolphin__editable_url="true")
        variant = {**base, "profile": "variacao", "base": "base.json", "modules": {"kde": {}},
                   "removals": {"kde": [], "programs": [], "modules": {"dolphin": ["filter_bar"]}}}
        resolved = profiles.resolve(variant, path=self.root / "v.json", loader=lambda _: base)
        self.assertEqual(profiles.flatten_modules(resolved.effective), {"dolphin:editable_url": "true"})

    def test_reference_is_only_the_one_provided(self):
        current = inventory()
        current.preferences = {"dolphin:filter_bar": "true"}
        self.assertEqual(references.compare_inventory(current)["dolphin:filter_bar"][0], "sem_referencia")
        baseline = references.from_preset(self.preset(dolphin__filter_bar="false"))
        self.assertEqual(references.compare_inventory(current, baseline)["dolphin:filter_bar"],
                         ("diferente_referencia", "false"))


if __name__ == "__main__":
    unittest.main()
