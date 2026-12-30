#!/usr/bin/env bash
# Chamado por "Abrir Configurador.desktop": abre a versão instalada ou instala a desta pasta.
set -euo pipefail

self=$(readlink -f -- "${BASH_SOURCE[0]}")
root=$(dirname -- "$(dirname -- "$self")")
app=/usr/bin/configurador-linux

open_app() {
    setsid -f "$app" >/dev/null 2>&1
}

up_to_date() {
    [[ -x $app ]] || return 1
    local site
    site=$(/usr/bin/python -I -c 'import sysconfig; print(sysconfig.get_path("purelib"))') || return 1
    diff -rq -x __pycache__ "$root/src/configurador_linux" "$site/configurador_linux" >/dev/null 2>&1 &&
        diff -rq "$root/presets" /usr/share/configurador-linux/presets >/dev/null 2>&1
}

finish() {
    local status=$?
    [[ -n ${build:-} ]] && rm -rf -- "$build"
    if ((status != 0)); then
        echo
        echo "A instalação não terminou. Nada precisa ser desfeito; leia a mensagem acima."
        echo "Se o pacman não encontrou algum pacote, atualize o sistema, reinicie e tente de novo."
        read -r -p "Pressione Enter para fechar." || true
    fi
}

install_app() {
    trap finish EXIT
    echo "Configurador de Linux: instalação"
    echo
    echo "O programa será construído a partir desta pasta e instalado com o pacman."
    echo "Sua senha será pedida. O pacman mostra o que vai instalar antes de continuar."
    echo
    local answer
    read -r -p "Continuar? [S/n] " answer
    if [[ ${answer,,} == n* ]]; then
        exit 0
    fi
    if ! command -v makepkg >/dev/null || ! command -v fakeroot >/dev/null; then
        sudo pacman -S --needed base-devel
    fi
    # O makepkg usa src/ como área de trabalho: construir numa cópia preserva o projeto.
    build=$(mktemp -d)
    cp -r -- "$root"/{PKGBUILD,pyproject.toml,README.md,src,packaging,presets} "$build"
    find "$build" \( -name __pycache__ -o -name '*.egg-info' \) -prune -exec rm -rf -- {} +
    cd -- "$build"
    PKGDEST=$build makepkg -sif
    open_app
    echo
    echo "Pronto. O Configurador de Linux também está no menu de aplicativos."
    sleep 4
}

if ((EUID == 0)); then
    echo "Abra como usuário comum, não como administrador." >&2
    exit 1
fi
if [[ ${1:-} == --instalar ]]; then
    install_app
elif up_to_date; then
    open_app
else
    exec konsole -e bash "$self" --instalar
fi
