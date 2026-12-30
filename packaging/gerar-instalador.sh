#!/usr/bin/env bash
# Gerar dist/Configurador-de-Linux-<versão>.tar.gz, com um instalador executável dentro.
# Rodar no Arch/CachyOS, como usuário comum, com as dependências de construção instaladas.
set -euo pipefail

root=$(dirname -- "$(dirname -- "$(readlink -f -- "${BASH_SOURCE[0]}")")")
build=$(mktemp -d)
trap 'rm -rf -- "$build"' EXIT

# O makepkg usa src/ como área de trabalho: construir numa cópia preserva o projeto.
cp -r -- "$root"/{PKGBUILD,pyproject.toml,README.md,src,packaging,presets} "$build"
find "$build" \( -name __pycache__ -o -name '*.egg-info' \) -prune -exec rm -rf -- {} +
(cd -- "$build" && PKGDEST=$build/out makepkg -f)

package=$(echo "$build"/out/configurador-linux-*.pkg.tar.zst)
name=${package##*/configurador-linux-}
version=${name%%-*}
digest=$(sha256sum -- "$package" | cut -d' ' -f1)
python=$(/usr/bin/python -I -c 'import sys; print("%d.%d" % sys.version_info[:2])')

# A lista de dependências vem do próprio pacote, para não divergir do PKGBUILD.
depends=$(bsdtar -xOf "$package" .PKGINFO | sed -n 's/^depend = //p' | tr '\n' ' ')

mkdir -p -- "$root/dist" "$build/release"
installer="$build/release/Instalar Configurador"
sed -e "s/@SHA256@/$digest/; s/@PYTHON@/$python/; s/@DEPENDS@/${depends% }/" \
    -e "/^@QML@$/{r $build/packaging/instalador.qml" -e 'd}' \
    -e "/^@LOGO@$/{r $build/src/configurador_linux/icon.svg" -e 'd}' "$root/packaging/instalador.sh" >"$installer"
cat -- "$package" >>"$installer"
chmod 755 "$installer"

output="$root/dist/Configurador-de-Linux-$version.tar.gz"
tar -czf "$output" -C "$build/release" "Instalar Configurador"
echo "Gerado: $output"
