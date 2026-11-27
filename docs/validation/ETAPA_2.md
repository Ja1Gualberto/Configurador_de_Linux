# Etapa 2 — aplicação segura e recuperação

## Resultado em 27/11/2026

**Etapa 2 entregue.** O fluxo da GUI foi exercitado em VMs instaladas com
Plasma 6.8.3/Wayland x86_64, uma por vez e com snapshots preservados.

| Destino | Cenário validado |
| --- | --- |
| Arch Linux | Prévia sem escrita, aplicação seletiva de cores, aplicação das quatro preferências, reaplicação e recuperação. |
| CachyOS | Mesmo fluxo com as quatro preferências e uma prova adicional importando o preset da conta de teste do Arch em outra conta e pasta pessoal. No teste cruzado, cores e ícones já coincidiam; só fonte e papel de parede foram alterados. |

Nas duas VMs, selecionar uma preferência deixou as demais intactas; recusar
a mudança não criou backup. A reaplicação não criou arquivos, novos backups
ou recursos duplicados. A recuperação detectou uma edição posterior de teste,
recusou a substituição sem confirmação explícita e, após autorização, verificou
os bytes e o modo de `kdeglobals` e a imagem anterior do Plasma. A lista de
pacotes do pacman permaneceu inalterada.

O wheel Python foi gerado, e 45 testes isolados passaram, incluindo
falha de backup, mudança entre prévia e execução, falha após escrita,
recurso inválido e restauração de um arquivo inicialmente ausente.

## Uso

1. Na tela inicial, escolha **Importar para aplicar…** e abra um preset v1.
2. Selecione as preferências e gere a prévia. Ela compara o destino sem
   gravar configurações, recursos ou backups. Dependências ausentes e
   formatos não reconhecidos ficam bloqueados. Quando selecionar programas
   na versão atual, consulte o [fluxo da etapa 3](ETAPA_3.md), que é
   executado antes da prévia de preferências.
3. Marque somente as mudanças que autoriza. Deixar desmarcado preserva o
   estado existente. Se o estado ou uma dependência mudou depois da prévia,
   gere outra; a aplicação não reutiliza uma autorização desatualizada.
4. Confira o relatório por item e guarde a identificação do backup.
   Para recuperar, use **Recuperar backup…**, escolha o registro e faça
   uma nova prévia. Substituir alterações posteriores exige uma confirmação
   adicional. A recuperação também guarda o estado que vai substituir.

## Comportamento e limites

- Compatibilidade: somente Arch Linux e CachyOS x86_64, KDE
  Plasma 6 e sessão Wayland. Diferenças de distribuição e versão em
  relação à origem são informadas. Temas, esquemas e famílias de fontes
  devem estar presentes no destino. Nada é baixado nem executado como root.
- Esquema de cores, tema de ícones e fonte geral: as ferramentas do KDE
  editam uma cópia privada de `kdeglobals`. Depois da comparação de
  concorrência, a cópia é publicada de uma vez. O esquema de cores inclui
  os grupos de paleta que o Plasma gera. A verificação usa novas consultas
  do Plasma e do Qt. Aplicativos já abertos podem precisar ser reabertos.
- Papel de parede: somente uma tela, plugin estático `org.kde.image`, com
  origem e destino recuperáveis. A alteração tipada no D-Bus modifica
  `Image` na tela 0, sem reescrever o arquivo ativo do shell. A recuperação
  usa a mesma API; não restaura outros parâmetros do Plasma nem promete
  igualdade byte a byte de `plasma-org.kde.plasma.desktop-appletsrc`. O
  backup registra esse arquivo para inspeção local. Imagens anteriores
  pessoais ou não reconhecidas bloqueiam a alteração automática.
- Um recurso importado é recodificado como PNG. O nome é derivado de seu
  SHA-256 no destino, nunca de um caminho escrito no preset. Fica em
  `$XDG_DATA_HOME/configurador-linux/wallpapers` (padrão `~/.local/share`),
  e é reutilizado quando o conteúdo e as permissões coincidem. A
  recuperação não remove imagens, pois podem ser referenciadas por outras
  recuperações. A imagem anterior precisa continuar disponível e intacta.
- Backups em `$XDG_STATE_HOME/configurador-linux/backups` (padrão
  `~/.local/state`), diretório 0700 e arquivos 0600. Podem conter dados
  locais e não devem ir para o Git. São retidos até remoção manual. O
  registro informa arquivo ausente. Recuperar `kdeglobals` restaura o
  arquivo inteiro, ou sua ausência; o relatório distingue isso da
  recuperação de papel de parede. Um registro interrompido não é tomado
  como prova de que a escrita terminou.
- Uma trava coordena instâncias do configurador. O procedimento verifica
  alterações de outros programas imediatamente antes de publicar o arquivo
  ou chamar o Plasma, mas não bloqueia esses outros programas. Evite abrir
  as configurações do Plasma para editar os mesmos itens simultaneamente.
  O relatório admite execução parcial; não há transação geral ou rollback
  automático. Não é feita nenhuma ação sobre pacotes ou sessão.

## Prova em VM

Executar somente em um convidado descartável com snapshot, usuário de teste e
KDE Wayland ativo. Usar um diretório privado novo para o artefato de teste e
os backups da prova:

```bash
workspace=$(mktemp -d)
PYTHONPATH=src python experiments/apply/acceptance.py "$workspace"
```

Para testar o caminho de outra conta, copiar `outgoing.json` à segunda VM
pelo canal de laboratório e executar lá com `--incoming /caminho/preset.json`.
A origem efetiva das preferências globais é a primeira conta; a imagem é
um recurso sintético já revisado no primeiro teste. O script usa a GUI
real com caminho de importação temporário no lugar do seletor nativo.
