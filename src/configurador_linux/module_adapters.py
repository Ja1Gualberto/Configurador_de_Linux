"""Adaptadores de leitura, planejamento, gravação e verificação dos módulos da etapa 5."""

import configparser
import io
import json
import os
from pathlib import Path
import re
import shutil
from tempfile import TemporaryDirectory

from . import adapters, local_state
from .module_specs import FIELDS_BY_ID, validate_field
from .security import Invalid, read_regular

# Mapeamento uniforme KConfig: item_id -> (arquivo_relativo, grupo, chave)
KCONFIG_FIELDS = {
    "dolphin:show_full_path": ("dolphinrc", "General", "ShowFullPath"),
    "dolphin:show_full_path_in_titlebar": ("dolphinrc", "General", "ShowFullPathInTitlebar"),
    "dolphin:remember_opened_tabs": ("dolphinrc", "General", "RememberOpenedTabs"),
    "dolphin:confirm_closing_multiple_tabs": ("dolphinrc", "General", "ConfirmClosingMultipleTabs"),
    "dolphin:editable_url": ("dolphinrc", "General", "EditableUrl"),
    "dolphin:filter_bar": ("dolphinrc", "General", "FilterBar"),
    "default_apps:terminal": ("kdeglobals", "General", "TerminalApplication"),
    "input:keyboard_layouts": ("kxkbrc", "Layout", "LayoutList"),
    "input:keyboard_variant": ("kxkbrc", "Layout", "VariantList"),
    "input:keyboard_options": ("kxkbrc", "Layout", "Options"),
    "input:kwin_switch_desktop_next": ("kglobalshortcutsrc", "kwin", "Switch to Next Desktop"),
    "input:kwin_switch_desktop_prev": ("kglobalshortcutsrc", "kwin", "Switch to Previous Desktop"),
    "workspace:virtual_desktops": ("kwinrc", "Desktops", "Number"),
    "workspace:desktop_rows": ("kwinrc", "Desktops", "Rows"),
    "workspace:screen_lock_auto": ("kscreenlockerrc", "Daemon", "Autolock"),
    "workspace:screen_lock_timeout_min": ("kscreenlockerrc", "Daemon", "Timeout"),
    "workspace:screen_lock_on_resume": ("kscreenlockerrc", "Daemon", "LockOnResume"),
    "workspace:notification_position": ("plasmanotifyrc", "Notifications", "PopupPosition"),
    "workspace:notification_timeout_sec": ("plasmanotifyrc", "Notifications", "PopupTimeout"),
    "workspace:power_dim_sec": ("powerdevilrc", "AC][Display", "DimDisplayIdleTimeoutSec"),
    "workspace:power_screen_off_sec": ("powerdevilrc", "AC][Display", "TurnOffDisplayIdleTimeoutSec"),
    "apps:kate.tab_width": ("katerc", "KTextEditor Document", "Tab Width"),
    "apps:kate.indent_width": ("katerc", "KTextEditor Document", "Indentation Width"),
    "apps:kate.replace_tabs": ("katerc", "KTextEditor Document", "ReplaceTabsDyn"),
    "apps:kate.show_spaces": ("katerc", "KTextEditor Document", "Show Spaces"),
    "apps:konsole.remember_window_size": ("konsolerc", "KonsoleWindow", "RememberWindowSize"),
    "apps:konsole.default_profile": ("konsolerc", "Desktop Entry", "DefaultProfile"),
}

# O KTextEditor grava este enum como número.
SHOW_SPACES_CODES = ("None", "Trailing", "All")

MIME_FIELDS = {
    "default_apps:browser": ("x-scheme-handler/https", "x-scheme-handler/http", "text/html"),
    "default_apps:file_manager": ("inode/directory",),
    "default_apps:text_editor": ("text/plain",),
}

VSCODE_FIELDS = {
    "apps:vscode.font_family": ("editor.fontFamily", str),
    "apps:vscode.font_size": ("editor.fontSize", int),
    "apps:vscode.tab_size": ("editor.tabSize", int),
    "apps:vscode.insert_spaces": ("editor.insertSpaces", bool),
    "apps:vscode.color_theme": ("workbench.colorTheme", str),
    "apps:vscode.icon_theme": ("workbench.iconTheme", str),
    "apps:vscode.auto_save": ("files.autoSave", str),
}

MANAGED_FILES = frozenset({rel for rel, _, _ in KCONFIG_FIELDS.values()}
                          | {"mimeapps.list", "Code/User/settings.json", "Code - OSS/User/settings.json"})


def _xdg_config():
    return Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")


def _kwrite_args(path, group, key, value):
    args = ["kwriteconfig6", "--file", str(path)]
    for part in group.split("]["):
        args.extend(["--group", part])
    args.extend(["--key", key, value])
    return args


def _kread_args(path, group, key):
    args = ["kreadconfig6", "--file", str(path)]
    for part in group.split("]["):
        args.extend(["--group", part])
    args.extend(["--key", key])
    return args


def _decode_kconfig_value(item_id, raw):
    if raw == "":
        return None
    if item_id == "workspace:notification_timeout_sec":
        try:
            return str(max(1, int(raw) // 1000))
        except ValueError:
            raise Invalid("Duração de notificação inválida.") from None
    if item_id.startswith("input:kwin_switch_desktop_"):
        return raw.split(",", 1)[0].strip()
    if item_id == "apps:kate.show_spaces":
        if raw not in ("0", "1", "2"):
            raise Invalid("Exibição de espaços desconhecida.")
        return SHOW_SPACES_CODES[int(raw)]
    return raw


def _encode_kconfig_value(item_id, value, current_raw=""):
    if item_id == "workspace:notification_timeout_sec":
        return str(int(value) * 1000)
    if item_id.startswith("input:kwin_switch_desktop_"):
        parts = current_raw.split(",", 2) if current_raw else []
        default = parts[1] if len(parts) > 1 else "none"
        label = parts[2] if len(parts) > 2 else KCONFIG_FIELDS[item_id][2]
        return f"{value},{default},{label}"
    if item_id == "apps:kate.show_spaces":
        return str(SHOW_SPACES_CODES.index(value))
    return value


def _read_kconfig_key(path, group, key, run, overrides=None):
    try:
        return run(*_kread_args(path, group, key), overrides=overrides)
    except Invalid:
        return ""


def _parse_mimeapps(file_obj):
    parser = configparser.RawConfigParser(strict=False)
    parser.optionxform = str
    if file_obj is not None:
        parser.read_string(file_obj.data.decode("utf-8"))
    return parser


def _dump_mimeapps(parser):
    buf = io.StringIO()
    parser.write(buf, space_around_delimiters=False)
    return buf.getvalue().encode("utf-8")


def _first_entry(value):
    return value.split(";", 1)[0].strip()


def _vscode_settings_rel(config_dir):
    if (config_dir / "Code/User/settings.json").is_file():
        return "Code/User/settings.json"
    if (config_dir / "Code - OSS/User/settings.json").is_file():
        return "Code - OSS/User/settings.json"
    return "Code/User/settings.json"


JSONC_TOKEN = re.compile(r'("(?:\\.|[^"\\\n])*")|//[^\n]*|/\*.*?\*/|,(?=\s*(?:(?://[^\n]*\n|/\*.*?\*/)\s*)*[}\]])', re.S)


def _read_vscode_json(file_obj, *, for_write=False):
    """Ler JSON com comentários e vírgulas finais; nunca reescrever um arquivo que os use."""
    if file_obj is None:
        return {}
    source = file_obj.data.decode("utf-8")
    plain = JSONC_TOKEN.sub(lambda match: match[1] or "", source)
    if for_write and plain != source:
        raise Invalid("settings.json tem comentários ou vírgulas finais e não será reescrito.")
    data = json.loads(plain)
    if not isinstance(data, dict):
        raise Invalid("Arquivo settings.json do VS Code inválido.")
    return data


def _desktop_exists(desktop_id):
    data_dirs = [
        Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share") / "applications",
        Path("/usr/local/share/applications"),
        Path("/usr/share/applications"),
    ]
    return any((folder / desktop_id).is_file() for folder in data_dirs)


def _installed_vscode_extensions(run=adapters.query, which=shutil.which):
    if not which("code"):
        return None
    try:
        out = run("code", "--list-extensions", timeout=15)
    except Invalid:
        return None
    exts = [line.strip() for line in out.splitlines() if line.strip()]
    return exts


def discover_modules(inventory, config_dir=None, run=adapters.query, which=shutil.which):
    """Captura preferências allowlisted dos módulos da etapa 5 sem cópia indiscriminada."""
    cfg = config_dir if config_dir is not None else _xdg_config()
    if which("kreadconfig6"):
        isolated = {"XDG_CONFIG_HOME": str(cfg), "DBUS_SESSION_BUS_ADDRESS": "unix:path=/nonexistent"}
        existing_files = {}
        for item_id, (rel, group, key) in KCONFIG_FIELDS.items():
            file_path = cfg / rel
            if rel not in existing_files:
                try:
                    existing_files[rel] = local_state.read(file_path) is not None
                except Invalid:
                    existing_files[rel] = False
                    inventory.warnings.append(f"Arquivo {rel} ignorado por permissão ou link inválido.")
            if not existing_files[rel]:
                continue
            raw = _read_kconfig_key(file_path, group, key, run, overrides=isolated)
            try:
                decoded = _decode_kconfig_value(item_id, raw)
                if decoded is None:
                    continue
                mod, fkey = item_id.split(":", 1)
                inventory.preferences[item_id] = validate_field(mod, fkey, decoded)
            except Invalid:
                inventory.warnings.append(f"{FIELDS_BY_ID[item_id].label}: valor ausente ou suspeito excluído.")
    else:
        inventory.warnings.append("kreadconfig6 ausente; módulos KConfig da etapa 5 não foram capturados.")

    try:
        mime_file = local_state.read(cfg / "mimeapps.list")
        if mime_file is not None:
            parser = _parse_mimeapps(mime_file)
            if parser.has_section("Default Applications"):
                section = parser["Default Applications"]
                for item_id, mimes in MIME_FIELDS.items():
                    val = _first_entry(section.get(mimes[0], ""))
                    if val:
                        try:
                            mod, fkey = item_id.split(":", 1)
                            inventory.preferences[item_id] = validate_field(mod, fkey, val)
                        except Invalid:
                            inventory.warnings.append(f"{FIELDS_BY_ID[item_id].label}: valor inválido excluído.")
    except (Invalid, OSError, UnicodeDecodeError, configparser.Error):
        inventory.warnings.append("mimeapps.list inacessível ou inválido.")

    vs_rel = _vscode_settings_rel(cfg)
    try:
        vs_file = local_state.read_optional(cfg / vs_rel)
        if vs_file is not None:
            vs_data = _read_vscode_json(vs_file)
            for item_id, (json_key, expected_type) in VSCODE_FIELDS.items():
                if json_key not in vs_data:
                    continue
                raw_val = vs_data[json_key]
                if expected_type is bool:
                    if type(raw_val) is not bool:
                        inventory.warnings.append(f"{FIELDS_BY_ID[item_id].label}: tipo inválido excluído.")
                        continue
                    str_val = "true" if raw_val else "false"
                elif expected_type is int:
                    if type(raw_val) is not int:
                        inventory.warnings.append(f"{FIELDS_BY_ID[item_id].label}: tipo inválido excluído.")
                        continue
                    str_val = str(raw_val)
                else:
                    str_val = str(raw_val) if isinstance(raw_val, str) else ""
                try:
                    mod, fkey = item_id.split(":", 1)
                    inventory.preferences[item_id] = validate_field(mod, fkey, str_val)
                except Invalid:
                    inventory.warnings.append(f"{FIELDS_BY_ID[item_id].label}: valor suspeito excluído.")
    except (Invalid, OSError, ValueError, UnicodeDecodeError):
        inventory.warnings.append("settings.json do VS Code inacessível ou inválido.")

    exts = _installed_vscode_extensions(run=run, which=which)
    if exts:
        try:
            inventory.preferences["apps:vscode.extensions"] = validate_field(
                "apps", "vscode.extensions", ",".join(exts)
            )
        except Invalid:
            inventory.warnings.append("Extensões do VS Code contêm entrada não suportada e foram excluídas.")


def _typed(item_id, value):
    expected_type = VSCODE_FIELDS[item_id][1]
    return value == "true" if expected_type is bool else expected_type(value)


class ExtendedDestination:
    """Operações de leitura, verificação e escrita segura para módulos da etapa 5."""

    def __init__(self, config_dir, run=adapters.query, which=shutil.which, desktop_exists=_desktop_exists):
        self.config = Path(config_dir)
        self.run = run
        self.which = which
        self.desktop_exists = desktop_exists

    def file_for(self, item_id):
        if item_id in KCONFIG_FIELDS:
            return KCONFIG_FIELDS[item_id][0]
        if item_id in MIME_FIELDS:
            return "mimeapps.list"
        if item_id in VSCODE_FIELDS:
            return _vscode_settings_rel(self.config)
        return ""

    def read_file(self, rel):
        return local_state.read_optional(self.config / rel)

    def restore_file(self, rel, expected, desired):
        if expected != desired:
            local_state.replace(self.config / rel, expected, desired)

    def read_values(self, requested):
        current = {}
        problems = {}
        files_cache = {}

        def get_file(rel):
            if rel not in files_cache:
                files_cache[rel] = local_state.read_optional(self.config / rel)
            return files_cache[rel]

        for item_id, wanted in requested.items():
            try:
                if item_id == "apps:vscode.extensions":
                    installed = _installed_vscode_extensions(run=self.run, which=self.which)
                    if installed is None:
                        current[item_id] = ""
                        problems[item_id] = "VS Code (code) ausente no destino para verificar extensões."
                    else:
                        wanted_set = set(wanted.split(","))
                        present = sorted(wanted_set & set(installed))
                        missing = sorted(wanted_set - set(installed))
                        current[item_id] = ",".join(present)
                        if missing:
                            problems[item_id] = (
                                "Extensões ausentes no destino (não são baixadas automaticamente): "
                                + ", ".join(missing)
                            )
                    continue

                if item_id in KCONFIG_FIELDS:
                    rel, group, key = KCONFIG_FIELDS[item_id]
                    if not self.which("kreadconfig6") or not self.which("kwriteconfig6"):
                        problems[item_id] = "Ferramentas kreadconfig6/kwriteconfig6 ausentes."
                        continue
                    file_obj = get_file(rel)
                    if file_obj is None:
                        current[item_id] = ""
                    else:
                        raw = _read_kconfig_key(self.config / rel, group, key, self.run)
                        current[item_id] = _decode_kconfig_value(item_id, raw) or ""
                    if item_id == "default_apps:terminal":
                        app_id = wanted if wanted.endswith(".desktop") else wanted + ".desktop"
                        if not self.desktop_exists(app_id) and not self.which(wanted):
                            problems[item_id] = "Terminal padrão não encontrado no destino."
                elif item_id in MIME_FIELDS:
                    file_obj = get_file("mimeapps.list")
                    parser = _parse_mimeapps(file_obj)
                    mimes = MIME_FIELDS[item_id]
                    if parser.has_section("Default Applications"):
                        vals = [_first_entry(parser["Default Applications"].get(m, "")) for m in mimes]
                        current[item_id] = vals[0] if len(set(vals)) == 1 else ""
                    else:
                        current[item_id] = ""
                    if not self.desktop_exists(wanted):
                        problems[item_id] = f"Aplicativo {wanted} não encontrado no destino."
                elif item_id in VSCODE_FIELDS:
                    rel = _vscode_settings_rel(self.config)
                    file_obj = get_file(rel)
                    vs_data = _read_vscode_json(file_obj)
                    json_key, _ = VSCODE_FIELDS[item_id]
                    try:
                        if vs_data.get(json_key) != _typed(item_id, wanted):
                            _read_vscode_json(file_obj, for_write=True)
                    except Invalid as error:
                        problems[item_id] = str(error)
                    if json_key not in vs_data:
                        current[item_id] = ""
                    else:
                        raw_val = vs_data[json_key]
                        current[item_id] = ("true" if raw_val else "false") if type(raw_val) is bool else str(raw_val)
            except (Invalid, OSError, ValueError, UnicodeDecodeError, configparser.Error):
                problems[item_id] = "Arquivo de configuração local inacessível ou inválido."
        return current, problems

    def write_file_items(self, rel, before, requested):
        if rel == "mimeapps.list":
            parser = _parse_mimeapps(before)
            if not parser.has_section("Default Applications"):
                parser.add_section("Default Applications")
            for item_id, wanted in requested.items():
                for mime in MIME_FIELDS[item_id]:
                    parser["Default Applications"][mime] = wanted
            after = local_state.File(_dump_mimeapps(parser), before.mode if before else 0o600)
            if after != before:
                local_state.replace(self.config / rel, before, after)
            return after

        if rel in ("Code/User/settings.json", "Code - OSS/User/settings.json"):
            target = self.config / rel
            data = _read_vscode_json(before, for_write=True)
            for item_id, wanted in requested.items():
                data[VSCODE_FIELDS[item_id][0]] = _typed(item_id, wanted)
            encoded = (json.dumps(data, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
            if len(encoded) > local_state.MAX_CONFIG:
                raise Invalid("settings.json acima do limite.")
            after = local_state.File(encoded, before.mode if before else 0o600)
            if after != before:
                local_state.ensure_parent(target)
                local_state.replace(target, before, after)
            return after

        # KConfig file editado em diretório temporário isolado antes de publicação atômica
        with TemporaryDirectory(prefix="configurador-mod-") as folder:
            temp_file = Path(folder) / Path(rel).name
            if before is not None:
                temp_file.write_bytes(before.data)
            isolated = {"XDG_CONFIG_HOME": folder, "DBUS_SESSION_BUS_ADDRESS": "unix:path=" + folder + "/no-bus"}
            for item_id, wanted in requested.items():
                _, group, key = KCONFIG_FIELDS[item_id]
                current_raw = _read_kconfig_key(temp_file, group, key, self.run, overrides=isolated) if before else ""
                encoded_val = _encode_kconfig_value(item_id, wanted, current_raw)
                self.run(*_kwrite_args(temp_file, group, key, encoded_val), overrides=isolated)
                if item_id == "input:keyboard_layouts":
                    self.run(*_kwrite_args(temp_file, "Layout", "Use", "true"), overrides=isolated)
            raw_bytes = read_regular(temp_file, local_state.MAX_CONFIG)
            after = local_state.File(raw_bytes, before.mode if before else 0o600)
            if after != before:
                local_state.replace(self.config / rel, before, after)
            return after
