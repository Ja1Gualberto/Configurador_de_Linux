# Empacotamento e integrações

O [`PKGBUILD`](../PKGBUILD) na raiz constrói o pacote nativo a partir de um
checkout revisado. Ele inclui o lançador desktop e três ações PolicyKit (pacotes oficiais, AUR e imagem da tela de login)
restritas aos auxiliares instalados em `/usr/lib/configurador-linux/`. O
[wheel Python](../src/README.md) sozinho não instala essas integrações.

No Arch/CachyOS atualizado, tenha `base-devel`, `python-build`,
`python-installer`, `python-setuptools` e `python-wheel` disponíveis.
Na raiz do projeto, construa **como usuário comum**:

```bash
makepkg
```

Em uma máquina em que se deseja instalar o produto, revise o pacote e então
autorize explicitamente a instalação nativa:

```bash
pacman -Qlp ./configurador-linux-1.2.0-1-any.pkg.tar.zst
sudo pacman -U ./configurador-linux-1.2.0-1-any.pkg.tar.zst
```

O formato de compressão é o configurado no `makepkg`; os comandos consideram
o padrão `.zst`. A primeira versão foi preparada para uso do checkout privado;
o empacotamento não concede uma licença de redistribuição. A GUI continua
rodando como usuário comum e não registra senhas nem administra a sessão.

Use uma sessão KDE com `polkit-kde-agent`. `yay`, `git` e `base-devel` são
necessários somente para AUR e devem ser preparados separadamente. Não se
alteram as regras de assinatura do pacman. Se a política do destino exigir
assinatura também para todo pacote local, ela prevalece.

Não armazenar pacotes binários, artefatos AUR ou conjuntos offline aqui. Não executar a GUI como root nem carregar código de uma cópia editável do projeto em processos privilegiados. A construção de pacotes AUR também não poderá ocorrer como root.

Consulte a [validação da etapa 3](../docs/validation/ETAPA_3.md) e o
[esquema de pastas](../docs/ESTRUTURA.md).

## Instalador para download

Em um Arch/CachyOS atualizado, com as dependências de construção acima:

```bash
packaging/gerar-instalador.sh
```

O resultado, `dist/Configurador-de-Linux-<versão>.tar.gz`, contém um único
executável com o pacote nativo dentro. `dist/` não entra no Git: anexe o arquivo
a uma versão em **Releases** no GitHub. Gere de novo quando o código mudar ou
quando o Arch trocar a versão do Python.

A janela (`instalador.qml`) usa o `qml6`, que vem com o Plasma e dispensa o
Python. Sem ele, ou se a instalação falhar, o instalador oferece o terminal.
