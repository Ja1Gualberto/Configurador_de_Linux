# Receita local: execute makepkg na raiz do checkout revisado.
pkgname=configurador-linux
pkgver=1.2.0
pkgrel=1
pkgdesc='Captura e aplicação de presets para KDE Plasma'
arch=('any')
license=('LicenseRef-Undeclared')
depends=('python' 'pyside6' 'pacman' 'polkit' 'zstd' 'reflector')
makedepends=('python-build' 'python-installer' 'python-setuptools' 'python-wheel')
optdepends=('plasma-workspace: configuração KDE e esquema de cores'
            'polkit-kde-agent: autorização gráfica na sessão KDE'
            'yay: obtenção de receitas AUR para revisão'
            'git: leitura de receitas AUR'
            'base-devel: ferramentas de construção AUR'
            'libkscreen: disposição dos monitores'
            'libpulse: áudio padrão e volume (pactl)'
            'plasma-login-manager: imagem da tela de login')
options=('!strip' '!debug')

build() {
    cd "$startdir"
    python -m build --wheel --no-isolation --outdir "$srcdir/wheels"
}

package() {
    local bridge="$startdir/src/configurador_linux/package_bridge.py"
    python -m installer --destdir="$pkgdir" "$srcdir/wheels/configurador_linux-${pkgver}-py3-none-any.whl"
    install -Dm755 "$bridge" "$pkgdir/usr/lib/configurador-linux/install-official"
    install -Dm755 "$bridge" "$pkgdir/usr/lib/configurador-linux/install-aur"
    install -Dm755 "$bridge" "$pkgdir/usr/lib/configurador-linux/install-login"
    install -Dm644 -t "$pkgdir/usr/share/configurador-linux/presets" "$startdir"/presets/*.json
    install -Dm644 "$startdir/packaging/integrations/org.configuradorlinux.packages.policy" \
        "$pkgdir/usr/share/polkit-1/actions/org.configuradorlinux.packages.policy"
    install -Dm644 "$startdir/packaging/integrations/org.configuradorlinux.Application.desktop" \
        "$pkgdir/usr/share/applications/org.configuradorlinux.Application.desktop"
    install -Dm644 "$startdir/src/configurador_linux/icon.svg" \
        "$pkgdir/usr/share/icons/hicolor/scalable/apps/org.configuradorlinux.Application.svg"
}
