#!/usr/bin/env bash
# Instalador de um arquivo só: este roteiro seguido do pacote já construído.
# Gerado por packaging/gerar-instalador.sh; os valores abaixo são preenchidos por ele.
set -euo pipefail

SHA256=@SHA256@
PYTHON=@PYTHON@
DEPENDS=(@DEPENDS@)
self=$(readlink -f -- "${BASH_SOURCE[0]}")

finish() {
    local status=$?
    [[ -n ${work:-} ]] && rm -rf -- "$work"
    if ((status != 0)); then
        echo
        echo "A instalação não terminou. Leia a mensagem acima."
        read -r -p "Pressione Enter para fechar." || true
    fi
}

confirm() {
    local answer
    read -r -p "$1 [S/n] " answer || return 1
    [[ ${answer,,} == @(|s|sim|y|yes) ]]
}

# Conferir o que o programa precisa e oferecer a instalação do que faltar.
ensure_dependencies() {
    local missing
    mapfile -t missing < <(pacman -T "${DEPENDS[@]}")
    ((${#missing[@]})) || return 0
    echo "Para funcionar, o Configurador precisa destes programas, que não estão instalados:"
    printf '  - %s\n' "${missing[@]}"
    echo
    if ! confirm "Instalar agora?"; then
        echo "Sem eles o Configurador não funciona. Nada foi instalado."
        exit 1
    fi
    sudo pacman -S --needed --asdeps "${missing[@]}" && return 0
    echo
    echo "Não deu certo. O mais comum é a lista de pacotes do sistema estar desatualizada."
    if ! confirm "Atualizar o sistema inteiro e tentar de novo?"; then
        exit 1
    fi
    sudo pacman -Syu --needed --asdeps "${missing[@]}"
}

extract_package() {
    local start
    start=$(awk '/^__PACOTE__$/ { print NR + 1; exit }' "$self")
    tail -n +"$start" -- "$self" >"$1"
    echo "$SHA256  $1" | sha256sum --check --status
}

install_app() {
    trap finish EXIT
    echo "Configurador de Linux: instalação"
    echo
    ensure_dependencies
    local here
    here=$(/usr/bin/python -I -c 'import sys; print("%d.%d" % sys.version_info[:2])')
    if [[ $here != "$PYTHON" ]]; then
        echo "Este instalador foi feito para Python $PYTHON, e este sistema usa $here."
        echo "Baixe a versão mais nova na página do projeto."
        exit 1
    fi
    echo "Sua senha será pedida. O pacman mostra o que vai instalar antes de continuar."
    echo
    work=$(mktemp -d)
    local package=$work/configurador-linux.pkg.tar.zst
    if ! extract_package "$package"; then
        echo "O arquivo está incompleto ou foi alterado. Baixe-o novamente."
        exit 1
    fi
    sudo pacman -U "$package"
    setsid -f /usr/bin/configurador-linux >/dev/null 2>&1
    echo
    echo "Pronto. O Configurador de Linux também está no menu de aplicativos."
    sleep 4
}

use_terminal() {
    [[ -z ${window:-} ]] || kill "$window" 2>/dev/null || true
    [[ -n ${work:-} ]] && rm -rf -- "$work"
    exec konsole -e bash "$self"
}

# Trocar o que a janela mostra: página, título, texto e detalhes.
show() {
    printf '%s\n' "$@" >"$work/state.new"
    mv -- "$work/state.new" "$work/state"
}

# Esperar um clique. Janela fechada encerra o instalador.
wait_click() {
    local line
    while read -r line <&"$events"; do
        [[ $line == "EVENT $1" ]] && return 0
    done
    exit 0
}

show_failure() {
    show retry "A instalação não terminou" \
        "O sistema pode estar desatualizado ou haver um conflito. No terminal você decide o que fazer." "$1"
    wait_click retry
    use_terminal
}

install_window() {
    trap 'rm -rf -- "$work"' EXIT
    work=$(mktemp -d)
    local package=$work/configurador-linux.pkg.tar.zst line="" events here plan status
    local notice="Confira o que será instalado. Sua senha será pedida em seguida."
    cat >"$work/window.qml" <<'QML'
@QML@
QML
    cat >"$work/logo.svg" <<'SVG'
@LOGO@
SVG
    show loading "Verificando o sistema…"
    exec {events}< <(QML_XHR_ALLOW_FILE_READ=1 QT_FORCE_STDERR_LOGGING=1 QT_MESSAGE_PATTERN='%{message}' \
        QT_LOGGING_RULES='' exec qml6 "$work/window.qml" -- "$work/state" 2>&1)
    window=$!
    while [[ $line != "EVENT ready" ]]; do
        read -r line <&"$events" || use_terminal # a janela não abriu
    done

    if ! extract_package "$package"; then
        show error "Arquivo incompleto" "O instalador está incompleto ou foi alterado. Baixe-o novamente."
        wait_click close
    fi
    # Sem Python instalado, vale a versão que o pacman instalaria.
    here=$(pacman -Q python 2>/dev/null | cut -d' ' -f2) || here=$(pacman -Sp --print-format %v python 2>/dev/null) || here=""
    if [[ -n $here && $here != "$PYTHON".* ]]; then
        show error "Versão do Python diferente" \
            "Este instalador foi feito para Python $PYTHON, e este sistema usa $here. Baixe a versão mais nova na página do projeto."
        wait_click close
    fi
    if ! plan=$(pacman -Up --print-format '• %n %v' "$package" 2>"$work/log"); then
        show_failure "$(tail -n 20 "$work/log")"
    fi

    if [[ -n $(pacman -T "${DEPENDS[@]}") ]]; then
        notice="Faltam programas que o Configurador usa. Eles serão instalados junto com ele:"
    fi

    while true; do
        show review "Instalar o Configurador de Linux" "$notice" "$plan"
        wait_click review
        show password "Aguardando sua senha…" "Digite a senha na janela de autorização do sistema."
        : >"$work/log"
        status=0
        pkexec pacman -U --noconfirm "$package" >"$work/log" 2>&1 &
        while kill -0 $! 2>/dev/null; do
            # A primeira linha do pacman indica que a senha foi aceita.
            if [[ -s $work/log && $(head -n 1 "$work/state") == password ]]; then
                show installing "Instalando…" "Isso pode levar alguns minutos. Não desligue o computador."
            fi
            sleep 0.3
        done
        wait $! || status=$?
        # 126 e 127: a autorização foi cancelada ou negada, e o pacman não rodou.
        ((status == 126 || status == 127)) || break
        notice="A autorização foi cancelada e nada foi instalado. Você pode tentar de novo."
    done
    ((status == 0)) || show_failure "$(tail -n 20 "$work/log")"

    show "done" "Tudo pronto" "O Configurador de Linux foi instalado e está no menu de aplicativos."
    wait_click "done"
    setsid -f /usr/bin/configurador-linux >/dev/null 2>&1
}

if ((EUID == 0)); then
    echo "Abra como usuário comum, não como administrador." >&2
    exit 1
fi
if [[ ! -t 0 ]]; then
    # Aberto com dois cliques. O qml6 vem com o Plasma e não depende do Python.
    if command -v qml6 >/dev/null && command -v pkexec >/dev/null; then
        install_window
        kill "$window" 2>/dev/null || true
        exit 0
    fi
    use_terminal
fi
install_app
exit 0
__PACOTE__
