# Etapa 5 — ampliação da cobertura

## Cobertura

| Módulo | Preferências |
| --- | --- |
| Dolphin | caminho completo (barra e título), lembrar abas, confirmar fechamento, endereço editável, barra de filtro |
| Aplicativos padrão | navegador, gerenciador de arquivos, editor de texto, terminal |
| Teclado e atalhos | layouts, variantes, opções XKB, próximo/anterior desktop |
| Workspace | desktops virtuais e linhas, bloqueio de tela, posição e duração das notificações, escurecer/desligar tela (AC) |
| Aplicativos | Kate (tabulação, indentação, espaços), Konsole (tamanho da janela, perfil padrão), VS Code (fonte, tabulação, temas, salvamento, extensões) |

Presets com esses itens usam o esquema v2. Cada arquivo alterado recebe backup.

### Áreas da sessão (segundo incremento, versão 1.1.0)

| Item | O que é transportado | Ao aplicar |
| --- | --- | --- |
| Painéis | posição, altura, alinhamento, ocultação, widgets `org.kde.*` e, deles, atalhos fixados e formato do relógio | **substitui todos os painéis** |
| Widgets da área de trabalho | tipo, posição e tamanho, na primeira tela | substitui os dessa tela |
| Regras de janelas | chaves conhecidas do `kwinrulesrc` | acrescenta ou substitui por identificador; preserva as demais |
| Monitores | modo, posição, escala, rotação, prioridade e ativação por conector | bloqueado se os conectores ou modos forem diferentes |
| Áudio | saída e entrada padrão, volume (até 100%) e mudo | bloqueado se o dispositivo não existir |
| Tela de bloqueio | imagem | — |
| Tela de login | imagem, somente plasmalogin | pede senha; exige o pacote nativo |
| Papel de parede | imagem da primeira tela | **a mesma imagem em todas as telas** (até 8) |

Os papéis de parede vão sempre **dentro do arquivo do preset**, sejam do
sistema ou da pasta do usuário: o preset leva a imagem consigo e não depende de
arquivos externos. Quem receber o preset recebe a imagem. Os metadados (EXIF)
são descartados; fotos grandes viram JPEG.

A comparação com padrões usa apenas uma referência fornecida pelo usuário
(`diagnose --reference` ou **Comparar com referência…**). Não há padrões
embutidos: faltam instalações limpas registradas que os sustentem.

## Limites

- KWin e atalhos só assumem os valores em uma nova sessão. O programa não
  encerra a sessão nem recarrega serviços.
- Mouse e touchpad ficam de fora: no Wayland são configurados por dispositivo.
- A exibição da barra de menus do Konsole fica de fora (sem chave estável).
- VS Code: `settings.json` com comentários ou vírgulas finais é lido, mas nunca
  reescrito. Extensões são apenas conferidas, sem download.
- Painéis de telas que não existem no destino ficam de fora, com aviso na
  prévia; se nenhum sobrar, vão para a primeira tela.
- Widgets de terceiros não são transportados, e os ajustes de widgets fora da
  tabela acima voltam ao padrão. A restauração recria os painéis anteriores
  com a mesma regra: ajustes fora da lista se perdem.
- A tela de login guarda somente o estado imediatamente anterior em
  `/var/lib/configurador-linux/login/`: restaure o backup mais recente. SDDM
  não é suportado.
- HDR, VRR, perfis de cor, perfis de placa de som e volume por aplicativo ficam
  de fora.
- Um layout de monitores ruim pode deixar uma tela sem imagem. Não há reversão
  automática por tempo; use a restauração.

## Verificações — 29/12/2026

- `python -m unittest discover -s tests -v`: 88 testes isolados aprovados.

Primeiro incremento:

- VMs Arch (Plasma 6.8.4) e CachyOS (Plasma 6.8.3), Dolphin e Kate 26.08.3,
  Wayland: pelo terminal, 29 itens aplicados, reaplicados sem gravação e
  recapturados; após reiniciar o convidado todos permaneceram, o KWin informou
  4 desktops em 2 linhas e os dois atalhos ficaram ativos; a restauração
  devolveu os arquivos byte a byte.
- Nomes das chaves do Kate, Dolphin e Konsole conferidos nos binários instalados.

Segundo incremento, pelo terminal, em VMs Arch (Plasma 6.8.4) e CachyOS
(Plasma 6.8.3), com uma segunda tela virtual (`krfb-virtualmonitor`) e uma
saída de áudio virtual:

- Painéis, widgets, regras, monitores, áudio, bloqueio e papel de parede:
  aplicados, conferidos, reaplicados sem gravação e restaurados.
- Papel de parede: as 2 telas ficaram com a mesma imagem.
- Tela de login: aplicada e restaurada com autorização PolicyKit nas duas VMs,
  com `/etc/plasmalogin.conf` idêntico ao original; na Arch, a imagem foi vista
  na tela de login após reiniciar.
- Na Arch, após reiniciar: monitores, painéis, widgets, regras, bloqueio e
  papel de parede permaneceram.

Não validados: fluxos gráficos destes módulos em sessão real (há um teste
isolado da interface), monitores físicos, três ou mais telas em sessão real
(há teste isolado), entrada de áudio real e áudio após reiniciar.

Não validados no primeiro incremento: VS Code, navegador padrão, o efeito visível das
opções de Dolphin, Kate, Konsole, bloqueio, notificações, energia e teclado, e
os fluxos gráficos destes módulos.

Para repetir, somente em convidado descartável com snapshot (o script altera a
configuração da conta):

```bash
PYTHONPATH=src python experiments/modules/acceptance.py apply /caminho/novo
# reiniciar o convidado e abrir a sessão
PYTHONPATH=src python experiments/modules/acceptance.py verify /caminho/novo
# áreas da sessão; a fase login exige o pacote nativo e pede senha
PYTHONPATH=src python experiments/session/acceptance.py session /caminho/outro
PYTHONPATH=src python experiments/session/acceptance.py login /caminho/mais-um
```
