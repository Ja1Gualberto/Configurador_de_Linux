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
    local package=$work/configurador-linux.pkg.tar.zst start
    start=$(awk '/^__PACOTE__$/ { print NR + 1; exit }' "$self")
    tail -n +"$start" -- "$self" >"$package"
    if ! echo "$SHA256  $package" | sha256sum --check --status; then
        echo "O arquivo está incompleto ou foi alterado. Baixe-o novamente."
        exit 1
    fi
    sudo pacman -U "$package"
    setsid -f /usr/bin/configurador-linux >/dev/null 2>&1
    echo
    echo "Pronto. O Configurador de Linux também está no menu de aplicativos."
    sleep 4
}

if ((EUID == 0)); then
    echo "Abra como usuário comum, não como administrador." >&2
    exit 1
fi
if [[ ! -t 0 ]]; then
    exec konsole -e bash "$self" # aberto com dois cliques: precisa de uma janela
fi
install_app
exit 0
__PACOTE__
