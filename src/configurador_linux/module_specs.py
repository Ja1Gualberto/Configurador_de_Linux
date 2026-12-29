"""Especificação declarativa dos módulos suportados, validação estrita e limites."""

from dataclasses import dataclass
import re

from . import structured
from .core import LABELS as KDE_LABELS, Capabilities
from .security import FONT, THEME, Invalid, text


BOOL_STR = r"true|false"
DESKTOP_ID = r"[A-Za-z0-9][A-Za-z0-9._-]{0,127}\.desktop"
TERM_APP = r"[A-Za-z0-9][A-Za-z0-9._-]{0,127}(?:\.desktop)?"
LAYOUTS = r"[a-z]{2,5}(?:,[a-z]{2,5}){0,7}"
VARIANTS = r"[A-Za-z0-9_-]{0,32}(?:,[A-Za-z0-9_-]{0,32}){0,7}"
XKB_OPTIONS = r"[A-Za-z0-9:_-]{1,48}(?:,[A-Za-z0-9:_-]{1,48}){0,7}"
SHORTCUT = r"(?:[A-Za-z0-9+]{1,32}|none)(?:,(?:[A-Za-z0-9+]{1,32}|none)){0,2}"
NOTIFY_POS = r"CloseToWidget|TopLeft|TopCenter|TopRight|BottomLeft|BottomCenter|BottomRight"
SHOW_SPACES = r"None|Trailing|All"
PROFILE_FILE = r"[A-Za-z0-9._-]{1,64}\.profile"
FONT_FAMILY = r"[A-Za-z0-9][A-Za-z0-9 .,'_-]{0,95}"
AUTO_SAVE = r"off|afterDelay|onFocusChange|onWindowChange"
VSCODE_EXT = r"[a-zA-Z0-9][a-zA-Z0-9_-]{0,63}\.[a-zA-Z0-9][a-zA-Z0-9._-]{0,63}"


@dataclass(frozen=True)
class FieldSpec:
    module: str
    key: str
    label: str
    pattern: str
    target_file: str
    min_int: int | None = None
    max_int: int | None = None
    is_list_of: str | None = None
    kind: str = ""

    @property
    def item_id(self):
        return self.key if self.module == "kde" else f"{self.module}:{self.key}"


@dataclass(frozen=True)
class ModuleSpec:
    name: str
    title: str
    capabilities: Capabilities
    files: tuple[str, ...]
    excluded: str
    limitations: str


MODULE_SPECS = {
    "kde": ModuleSpec(
        name="kde",
        title="KDE Plasma — aparência",
        capabilities=Capabilities(detect=True, capture=True, plan=True, apply=True, verify=True),
        files=("kdeglobals", "plasma-org.kde.plasma.desktop-appletsrc"),
        excluded="Dados pessoais, temas executáveis e caminhos da pasta pessoal.",
        limitations="Requer Arch/CachyOS x86_64 com Plasma 6 Wayland; papel de parede limitado a 1 tela.",
    ),
    "dolphin": ModuleSpec(
        name="dolphin",
        title="Dolphin — navegação",
        capabilities=Capabilities(detect=True, capture=True, plan=True, apply=True, verify=True),
        files=("dolphinrc",),
        excluded="[MainWindow], histórico recente, abas abertas e associações locais.",
        limitations="Requer kreadconfig6/kwriteconfig6; janelas já abertas do Dolphin podem precisar ser reabertas.",
    ),
    "default_apps": ModuleSpec(
        name="default_apps",
        title="Aplicativos padrão",
        capabilities=Capabilities(detect=True, capture=True, plan=True, apply=True, verify=True),
        files=("mimeapps.list", "kdeglobals"),
        excluded="Associações personalizadas arbitrárias fora das quatro categorias declaradas.",
        limitations="Exige que o arquivo .desktop escolhido exista no destino.",
    ),
    "input": ModuleSpec(
        name="input",
        title="Teclado e atalhos",
        capabilities=Capabilities(detect=True, capture=True, plan=True, apply=True, verify=True),
        files=("kxkbrc", "kglobalshortcutsrc"),
        excluded="Seções por ID físico de dispositivo ([Libinput][vendor][product]) e scripts/atalhos personalizados.",
        limitations="Mouse e touchpad são configurados por dispositivo no Wayland e ficam de fora, assim como atalhos com comandos.",
    ),
    "workspace": ModuleSpec(
        name="workspace",
        title="Workspace, bloqueio, notificações e energia",
        capabilities=Capabilities(detect=True, capture=True, plan=True, apply=True, verify=True),
        files=("kwinrc", "kscreenlockerrc", "plasmanotifyrc", "powerdevilrc"),
        excluded="Disposição física de monitores, volumes/sinks de áudio, widgets/painéis e SDDM root.",
        limitations="Energia cobre apenas tempos AC portáveis; hardware de tela/tampa varia por máquina.",
    ),
    "apps": ModuleSpec(
        name="apps",
        title="Editores e aplicativos selecionados",
        capabilities=Capabilities(detect=True, capture=True, plan=True, apply=True, verify=True),
        files=("katerc", "konsolerc", "Code/User/settings.json"),
        excluded="Tokens, proxies com credenciais, histórico, sessões e extensões não verificadas.",
        limitations="Extensões do VS Code são verificadas no destino, nunca baixadas automaticamente.",
    ),
}

def _live(name, title, files, excluded, limitations):
    return ModuleSpec(name, title, Capabilities(detect=True, capture=True, plan=True, apply=True, verify=True),
                      files, excluded, limitations)


MODULE_SPECS.update({spec.name: spec for spec in (
    _live("shell", "Painéis e widgets", (), "Widgets de terceiros e configurações fora da lista.",
          "Aplicar substitui todos os painéis; ajustes de widgets fora da lista voltam ao padrão."),
    _live("windows", "Regras de janelas", ("kwinrulesrc",), "Chaves desconhecidas e texto suspeito.",
          "Acrescenta ou substitui regras; não remove as do destino."),
    _live("display", "Monitores", (), "Perfis de cor, HDR e VRR.",
          "Exige os mesmos conectores e modos no destino."),
    _live("audio", "Áudio", (), "Volume acima de 100%, perfis de placa e fluxos por aplicativo.",
          "Exige o mesmo dispositivo no destino."),
    _live("login", "Telas de login e bloqueio", ("kscreenlockerrc", "/etc/plasmalogin.conf"),
          "Login automático, usuários e sessões.", "Login somente com plasmalogin e o pacote nativo."),
)})

FIELD_LIST = (
    FieldSpec("shell", "panels", "Painéis e seus widgets", "", "", kind="panels"),
    FieldSpec("shell", "desktop_widgets", "Widgets da área de trabalho", "", "", kind="desktop_widgets"),
    FieldSpec("windows", "rules", "Regras de janelas", "", "kwinrulesrc", kind="rules"),
    FieldSpec("display", "layout", "Disposição dos monitores", "", "", kind="layout"),
    FieldSpec("audio", "output", "Saída de áudio padrão", "", "", kind="audio"),
    FieldSpec("audio", "input", "Entrada de áudio padrão", "", "", kind="audio"),
    FieldSpec("login", "screen", "Papel de parede da tela de login", r"default|[0-9a-f]{64}", ""),
    FieldSpec("login", "lock_wallpaper", "Papel de parede da tela de bloqueio", r"default|[0-9a-f]{64}", ""),
    # Dolphin
    FieldSpec("dolphin", "show_full_path", "Dolphin: caminho completo na barra", BOOL_STR, "dolphinrc"),
    FieldSpec("dolphin", "show_full_path_in_titlebar", "Dolphin: caminho completo no título", BOOL_STR, "dolphinrc"),
    FieldSpec("dolphin", "remember_opened_tabs", "Dolphin: lembrar abas abertas", BOOL_STR, "dolphinrc"),
    FieldSpec("dolphin", "confirm_closing_multiple_tabs", "Dolphin: confirmar ao fechar abas", BOOL_STR, "dolphinrc"),
    FieldSpec("dolphin", "editable_url", "Dolphin: barra de endereço editável", BOOL_STR, "dolphinrc"),
    FieldSpec("dolphin", "filter_bar", "Dolphin: exibir barra de filtro", BOOL_STR, "dolphinrc"),
    # Aplicativos padrão
    FieldSpec("default_apps", "browser", "Aplicativo padrão: navegador", DESKTOP_ID, "mimeapps.list"),
    FieldSpec("default_apps", "file_manager", "Aplicativo padrão: arquivos", DESKTOP_ID, "mimeapps.list"),
    FieldSpec("default_apps", "text_editor", "Aplicativo padrão: editor de texto", DESKTOP_ID, "mimeapps.list"),
    FieldSpec("default_apps", "terminal", "Aplicativo padrão: terminal", TERM_APP, "kdeglobals"),
    # Entrada e atalhos seguros
    FieldSpec("input", "keyboard_layouts", "Teclado: layouts", LAYOUTS, "kxkbrc"),
    FieldSpec("input", "keyboard_variant", "Teclado: variantes", VARIANTS, "kxkbrc"),
    FieldSpec("input", "keyboard_options", "Teclado: opções XKB", XKB_OPTIONS, "kxkbrc"),
    FieldSpec("input", "kwin_switch_desktop_next", "Atalho KWin: próximo desktop", SHORTCUT, "kglobalshortcutsrc"),
    FieldSpec("input", "kwin_switch_desktop_prev", "Atalho KWin: desktop anterior", SHORTCUT, "kglobalshortcutsrc"),
    # Workspace, bloqueio, notificações e energia
    FieldSpec("workspace", "virtual_desktops", "Desktops virtuais: quantidade", r"[0-9]{1,2}", "kwinrc", 1, 20),
    FieldSpec("workspace", "desktop_rows", "Desktops virtuais: linhas", r"[0-9]", "kwinrc", 1, 5),
    FieldSpec("workspace", "screen_lock_auto", "Bloqueio de tela: automático", BOOL_STR, "kscreenlockerrc"),
    FieldSpec("workspace", "screen_lock_timeout_min", "Bloqueio de tela: tempo (min)", r"[0-9]{1,4}", "kscreenlockerrc", 0, 1440),
    FieldSpec("workspace", "screen_lock_on_resume", "Bloqueio de tela: ao retomar", BOOL_STR, "kscreenlockerrc"),
    FieldSpec("workspace", "notification_position", "Notificações: posição", NOTIFY_POS, "plasmanotifyrc"),
    FieldSpec("workspace", "notification_timeout_sec", "Notificações: duração (s)", r"[0-9]{1,2}", "plasmanotifyrc", 1, 60),
    FieldSpec("workspace", "power_dim_sec", "Energia AC: escurecer tela (s)", r"[0-9]{1,4}", "powerdevilrc", 0, 3600),
    FieldSpec("workspace", "power_screen_off_sec", "Energia AC: desligar tela (s)", r"[0-9]{1,4}", "powerdevilrc", 0, 7200),
    # Aplicativos selecionados
    FieldSpec("apps", "kate.tab_width", "Kate: largura da tabulação", r"[0-9]{1,2}", "katerc", 1, 16),
    FieldSpec("apps", "kate.indent_width", "Kate: largura da indentação", r"[0-9]{1,2}", "katerc", 1, 16),
    FieldSpec("apps", "kate.replace_tabs", "Kate: substituir tabs por espaços", BOOL_STR, "katerc"),
    FieldSpec("apps", "kate.show_spaces", "Kate: exibir espaços", SHOW_SPACES, "katerc"),
    FieldSpec("apps", "konsole.remember_window_size", "Konsole: lembrar tamanho", BOOL_STR, "konsolerc"),
    FieldSpec("apps", "konsole.default_profile", "Konsole: perfil padrão", PROFILE_FILE, "konsolerc"),
    FieldSpec("apps", "vscode.font_family", "VS Code: família da fonte", FONT_FAMILY, "Code/User/settings.json"),
    FieldSpec("apps", "vscode.font_size", "VS Code: tamanho da fonte", r"[0-9]{1,2}", "Code/User/settings.json", 6, 48),
    FieldSpec("apps", "vscode.tab_size", "VS Code: tamanho da tabulação", r"[0-9]{1,2}", "Code/User/settings.json", 1, 16),
    FieldSpec("apps", "vscode.insert_spaces", "VS Code: inserir espaços", BOOL_STR, "Code/User/settings.json"),
    FieldSpec("apps", "vscode.color_theme", "VS Code: tema de cores", THEME, "Code/User/settings.json"),
    FieldSpec("apps", "vscode.icon_theme", "VS Code: tema de ícones", THEME, "Code/User/settings.json"),
    FieldSpec("apps", "vscode.auto_save", "VS Code: salvamento automático", AUTO_SAVE, "Code/User/settings.json"),
    FieldSpec("apps", "vscode.extensions", "VS Code: extensões instaladas", r".+", "vscode-cli", is_list_of=VSCODE_EXT),
)

FIELDS_BY_MODULE = {}
FIELDS_BY_ID = {}
ALL_LABELS = dict(KDE_LABELS)

for _spec in FIELD_LIST:
    FIELDS_BY_MODULE.setdefault(_spec.module, {})[_spec.key] = _spec
    FIELDS_BY_ID[_spec.item_id] = _spec
    ALL_LABELS[_spec.item_id] = _spec.label


def split_item_id(item_id):
    if item_id in KDE_LABELS:
        return "kde", item_id
    if ":" in item_id:
        module, key = item_id.split(":", 1)
        if module in FIELDS_BY_MODULE and key in FIELDS_BY_MODULE[module]:
            return module, key
    raise Invalid("Identificador de preferência fora da cobertura suportada.")


def validate_field(module, key, value):
    if module == "kde":
        if key not in KDE_LABELS:
            raise Invalid("Preferência KDE não suportada.")
        if key == "wallpaper":
            return text(value, r"default|[0-9a-f]{64}")
        return text(value, FONT if key == "font" else THEME)
    spec = FIELDS_BY_MODULE.get(module, {}).get(key)
    if spec is None:
        raise Invalid("Preferência de módulo fora da cobertura suportada.")
    if spec.kind:
        return structured.canonical(spec.kind, value)
    if spec.is_list_of:
        if not isinstance(value, str) or not value or len(value) > 8192:
            raise Invalid("Lista de itens inválida.")
        parts = [p.strip() for p in value.split(",")]
        if len(parts) > 256 or len(set(parts)) != len(parts):
            raise Invalid("Lista de itens inválida ou duplicada.")
        for item in parts:
            text(item, spec.is_list_of)
        return ",".join(sorted(parts))
    checked = text(value, spec.pattern)
    if spec.min_int is not None and spec.max_int is not None:
        num = int(checked)
        if not spec.min_int <= num <= spec.max_int:
            raise Invalid("Valor numérico fora dos limites seguros.")
    return checked


def display_value(item_id, value):
    """Valor curto para prévias e relatórios; imagens e estruturas não são despejadas."""
    spec = FIELDS_BY_ID.get(item_id)
    if spec and spec.kind and value:
        return structured.summarize(spec.kind, value)
    if len(value) == 64 and (item_id == "wallpaper" or item_id.startswith("login:")):
        return f"Imagem ({value[:12]}…)"
    return value
