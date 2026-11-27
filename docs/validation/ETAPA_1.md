# Etapa 1 — captura gráfica entregue

## Resultado da aceitação em 26/11/2026

O mesmo wheel Python foi carregado como usuário comum em duas VMs instaladas,
uma por vez, com sessão KDE Wayland ativa. A prova abriu a janela do produto,
selecionou as quatro preferências e dois programas, revisou, confirmou,
exportou e releu o JSON. Só a escolha do nome no diálogo de arquivo foi
substituída por um caminho temporário. O diagnóstico, as consultas, o widget
de seleção, o serviço de exportação e a validação usaram o código real.

| VM x86_64 | Plasma (pacote) | Inventário observado | Preset exportado | Verificação da origem |
| --- | --- | ---: | --- | --- |
| Arch Linux | 6.8.3-1 | 620 programas | 4 preferências, 2 programas, 1 imagem | `kdeglobals`, configuração do Plasma e lista de pacotes idênticos |
| CachyOS | 6.8.3-1.1 | 1195 programas | 4 preferências, 2 programas, 1 imagem | Mesmas três comparações passaram |

Python 3.14.10 e PySide6 6.12.0 nas VMs. A prova comparou os hashes de
`kdeglobals`, `plasma-org.kde.plasma.desktop-appletsrc` e da saída de `pacman -Q`
antes de abrir a janela e depois de fechar. Conferiu seleção exata, origem dos
dois programas, ausência do caminho da home, integridade dos recursos e modo
0600 do arquivo. Nenhuma instalação de pacotes fez parte desta aceitação.

Para repetir **dentro de cada VM preparada na etapa 0**, com checkout
disponível, sessão Wayland ativa e `otf-commit-mono` da prova AUR instalado:

```bash
PYTHONPATH=src python experiments/capture/acceptance.py arch
# Na outra VM:
PYTHONPATH=src python experiments/capture/acceptance.py cachyos
```

Para testar o artefato empacotado, substituir `src` pelo caminho absoluto do
wheel puro Python. No host, `python -m unittest discover -s tests -v` passou
com 36 testes (7 do produto e 29 do laboratório). Foi usado `unittest` com
`QtTest` do PySide6, em vez de adicionar pytest/pytest-qt.

## Cobertura e limites

- **CA-01 e CA-02:** esquema de cores efetivo indicado pelo Plasma; tema de
  ícones e fonte geral efetivos para o aplicativo Qt; papel de parede da tela
  única com plugin `org.kde.image`. São valores atuais, sem inferência de que
  o usuário os alterou. Ícones e fontes requerem os recursos locais no destino.
- **Papel de parede:** o padrão sem uma imagem explícita é representado por
  `default`. Somente PNG/JPEG sob `/usr/share/wallpapers`, sem links, pode
  ser incluído como recurso. O produto decodifica a imagem e grava os pixels
  como PNG, sem carregar comentários ou caminhos da origem para o manifesto.
  Limites: 12 MiB na leitura e na imagem exportada, 32 megapixels. Fotos
  pessoais, pastas de tema em vez de arquivos, slideshows e múltiplas telas
  não são capturados; uma exclusão não bloqueia os outros itens.
- **CA-03:** a correspondência única de nome e versão com `pacman -Sl` informa
  o repositório disponível nas bases locais, não uma prova de quem construiu
  o pacote instalado. Nome ausente das bases: `external`. Versão divergente,
  correspondência ambígua ou consulta às bases indisponível: `unknown`.
  `aur-user-confirmed` exige confirmação explícita de procedência de um
  pacote externo. A prova usou a fonte construída do commit revisado na
  etapa 0. Não há consulta ao AUR nem execução de `PKGBUILD` na captura.
- **CA-07:** somente campos conhecidos passam para a revisão. Valores com
  formatos suspeitos, padrões conhecidos de credenciais ou caminhos pessoais
  são excluídos com aviso sem reproduzir o conteúdo. Usuário e home aparecem
  apenas no diagnóstico. O usuário revisa nomes e a miniatura do recurso;
  não há varredura universal de segredos nem análise do texto visível na imagem.

## Contrato do preset simples (v1)

Exemplo de seleção de uma única preferência:

```json
{
  "schema_version": 1,
  "environment": {"distribution": "arch", "architecture": "x86_64", "desktop": "KDE", "session": "wayland", "plasma": "6.8.3-1"},
  "modules": {"kde": {"colors": "BreezeLight"}},
  "programs": [],
  "resources": {}
}
```

`modules.kde` contém somente as chaves selecionadas dentre `colors`, `icons`,
`font` e `wallpaper`. `programs` contém nome, versão observada, origem e
repositório (ou `null`). Quando há imagem, `wallpaper` referencia o SHA-256
dos pixels **codificados como PNG**; `resources` usa esse digest como chave,
com `media_type` e bytes em `base64`. Isso dispensa caminhos absolutos ou
expansão de variáveis da origem. Recursos não selecionados ficam de fora.

`storage.load()` aceita um arquivo regular de até 20 MiB e valida o esquema,
tipos, campos, duplicatas, referências e integridade antes de devolvê-lo como
dados. Não existe execução do conteúdo importado. A exportação usa um novo
arquivo privado, recusa caminhos com travessia ou links e não substitui um
destino existente. Para aplicação e restauração, ver a
[etapa 2](ETAPA_2.md).
