# Provas de preferências KDE — etapa 0

Execute `python experiments/kde/kconfig_probe.py` como usuário comum em uma VM
com `kreadconfig6` e `kwriteconfig6`. O script usa um `kdeglobals` sintético
em diretório temporário e verifica leitura de chaves ausentes, escrita,
reaplicação, preservação de uma chave não gerenciada e restauração byte a byte.
Não abre arquivos reais do usuário nem comprova atualização visual.

## Preferências investigadas

| Preferência | Candidato | Limite |
| --- | --- | --- |
| Cores | `plasma-apply-colorscheme` com nomes locais de esquemas; verificação via `--list-schemes` e `General/ColorScheme` | A ferramenta escreve mais que o identificador. Para recuperar ausência anterior da chave e outras diferenças, verificar também o arquivo; não sobrescrever alterações concorrentes. |
| Ícones | KConfig `kdeglobals`, `Icons/Theme` | Ler/escrever em arquivo não comprova atualização da sessão. Confirmar existência do tema no destino. |
| Fonte geral | KConfig `kdeglobals`, `General/font` | Valor serializado pelo Qt; passagem por KConfig não valida disponibilidade da fonte, semântica do formato ou atualização visual. |
| Papel de parede | `org.kde.PlasmaShell.wallpaper(uint)` no D-Bus para leitura; `plasma-apply-wallpaperimage` é candidato para escrita de uma imagem | Tela, plugin e estado padrão precisam ser distinguidos. `Image` vazio não significa caminho inexistente. Não executar scripts vindos de presets. |

Consultar o [registro da etapa 0](../../docs/validation/ETAPA_0.md) para
distinguir resultados reais, testes isolados e pendências.
