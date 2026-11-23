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
| Papel de parede | `org.kde.PlasmaShell.wallpaper(uint)` para leitura, `plasma-apply-wallpaperimage` para aplicar e `setWallpaper` para restaurar o padrão observado | Provado somente com `org.kde.image`, uma tela e estado inicial padrão. `Image` vazio não significa caminho inexistente. Não executar scripts vindos de presets. |

## Prova de papel de parede na sessão

Somente na VM com snapshot, em sessão KDE Wayland como usuário comum:

1. Confirmar que há apenas uma tela e guardar uma cópia privada de
   `plasma-org.kde.plasma.desktop-appletsrc` e da resposta à leitura de
   `wallpaper(uint)` para a tela 0. Neste cenário só prosseguir quando
   `wallpaperPlugin` for `org.kde.image` e `Image` e `ImageDefault` forem vazios.
2. Usar `plasma-apply-wallpaperimage` com uma imagem local de teste distribuída
   pelo sistema. Conferir `Image` no D-Bus e a mudança visual após a transição.
   Reaplicar a mesma imagem e comparar o mapa retornado.
3. Se não houver diferenças inesperadas no mapa, restaurar `Image` vazio na
   mesma tela pelo método tipado `setWallpaper`. Conferir o mapa inteiro e
   o papel de parede visível após a animação.

As chamadas no barramento da sessão foram:

```bash
busctl --user --json=short call org.kde.plasmashell /PlasmaShell \
  org.kde.PlasmaShell wallpaper u 0

busctl --user call org.kde.plasmashell /PlasmaShell \
  org.kde.PlasmaShell setWallpaper 'sa{sv}u' org.kde.image 1 Image s '' 0
```

A segunda chamada **altera** o papel de parede; não usar como restauração
genérica sem confirmar o estado original. O teste não exigiu encerrar a sessão,
mas não comprovou igualdade byte a byte do arquivo nem persistência após outro
login. Múltiplas telas, outros plugins e seleção original personalizada não
foram validados.

Consultar o [registro da etapa 0](../../docs/validation/ETAPA_0.md) para
distinguir resultados reais, testes isolados e pendências.
