# Etapa 5 — ampliação da cobertura (primeiro incremento)

## Cobertura

| Módulo | Preferências |
| --- | --- |
| Dolphin | caminho completo (barra e título), lembrar abas, confirmar fechamento, endereço editável, barra de filtro |
| Aplicativos padrão | navegador, gerenciador de arquivos, editor de texto, terminal |
| Teclado e atalhos | layouts, variantes, opções XKB, próximo/anterior desktop |
| Workspace | desktops virtuais e linhas, bloqueio de tela, posição e duração das notificações, escurecer/desligar tela (AC) |
| Aplicativos | Kate (tabulação, indentação, espaços), Konsole (tamanho da janela, perfil padrão), VS Code (fonte, tabulação, temas, salvamento, extensões) |

Presets com esses itens usam o esquema v2. Cada arquivo alterado recebe backup.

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
- Painéis, widgets, regras de janelas, monitores, áudio e tela de login não
  foram implementados.

## Verificações — 29/12/2026

- `python -m unittest discover -s tests -v`: 78 testes isolados aprovados.
- VMs Arch (Plasma 6.8.4) e CachyOS (Plasma 6.8.3), Dolphin e Kate 26.08.3,
  Wayland: pelo terminal, 29 itens aplicados, reaplicados sem gravação e
  recapturados; após reiniciar o convidado todos permaneceram, o KWin informou
  4 desktops em 2 linhas e os dois atalhos ficaram ativos; a restauração
  devolveu os arquivos byte a byte.
- Nomes das chaves do Kate, Dolphin e Konsole conferidos nos binários instalados.

Não validados em sessão real: VS Code, navegador padrão, o efeito visível das
opções de Dolphin, Kate, Konsole, bloqueio, notificações, energia e teclado, e
os fluxos gráficos destes módulos.

Para repetir, somente em convidado descartável com snapshot (o script altera a
configuração da conta):

```bash
PYTHONPATH=src python experiments/modules/acceptance.py apply /caminho/novo
# reiniciar o convidado e abrir a sessão
PYTHONPATH=src python experiments/modules/acceptance.py verify /caminho/novo
```
