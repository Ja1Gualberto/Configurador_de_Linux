# Etapa 3 — programas e primeira versão

## Como usar

Com o [pacote nativo](../../packaging/README.md) instalado em uma sessão
KDE Wayland, inicie `configurador-linux`. Em **Importar para aplicar…**,
marque as preferências e programas do preset desejados.

1. **Oficiais:** confira todo o lote exibido, incluindo dependências e
   atualizações. A seleção é por `repositório/nome` existente no destino;
   não há conversão entre repositórios de Arch e CachyOS. Um pacote do
   repositório de menor prioridade é bloqueado se outro oferece o mesmo
   nome, em vez de instalar uma versão que seria substituída no próximo
   upgrade. Se concordar,
   confirme o lote e autorize a ação oficial no agente KDE.
2. **AUR:** para cada pacote cuja origem foi confirmada na captura, obtenha
   a receita com `yay`. Revise a versão e o commit realmente obtidos e
   todos os arquivos apresentados. Autorize a construção **sem root**.
   Confira separadamente a versão, o hash e os caminhos do pacote produzido
   antes de pedir a autorização administrativa para aquele artefato.
3. Confira o relatório. Se todos os programas selecionados foram confirmados,
   gere a prévia das preferências e autorize as mudanças como na
   [etapa 2](ETAPA_2.md). Se houve falha, corrija a causa e gere nova prévia
   ou volte à seleção e desmarque explicitamente o programa. Por precaução,
   o preset v1 trata todos os programas selecionados como possíveis
   dependências das preferências selecionadas: não há um mapa mais granular.

Programa já presente é preservado e sua versão observada é apresentada. A
presença local, sozinha, não prova a procedência do que foi instalado antes.
Origem desconhecida ou externa não é promovida a AUR pelo configurador.

## Privilégios, atualização e cobertura

- A prévia oficial lê as bases locais com `pacman -Su --print`. A operação
  aprovada usa `pacman -Su --needed`, sem atualizar índices pela interface.
  Assim, todos os upgrades que o pacman planejar com as bases atuais
  integram o lote, e não ocorre uma sincronização parcial. Se bases
  estiverem ausentes, desatualizadas ou o espelho recusar o download,
  atualize o sistema pelo procedimento da distribuição e gere nova prévia.
- A GUI/serviços não rodam como root. A política exige autenticação de
  administrador na sessão ativa, sem retenção. O auxiliar instalado e
  pertencente a root aceita dados limitados por um protocolo fechado, não
  argumentos ou comandos arbitrários. Ele reconfere o lote e compara
  o resumo real do pacman já sob a trava do gerenciador antes de confirmar.
  A única pergunta respondida além da confirmação final é a escolha de
  provedor nos repositórios, sempre com a opção padrão do pacman, e o
  resumo ainda precisa ser idêntico ao autorizado. Perguntas sobre troca de
  pacote, remoção, conflito, chave ou grupo não recebem aprovação. A configuração, as assinaturas e os hooks do
  pacman permanecem sob controle da distribuição.
- `yay` é usado para obter o commit da receita; não se chama `yay -S`.
  A revisão não executa o `PKGBUILD`. A construção usa uma cópia dos bytes
  apresentados, em diretório temporário, via `makepkg`, sem instalar
  dependências nem o próprio pacote. É execução de código com os acessos
  da conta atual, **não uma sandbox**. Receitas sem confiança não devem
  ser executadas, mesmo quando as restrições estruturais passam.
- Cobertura AUR intencionalmente estreita: receita textual, um pacote,
  versão estável, fontes remotas HTTPS com SHA-256, sem `SKIP` ou VCS.
  Não são aceitos scripts de instalação, pacotes divididos, substitutos,
  upgrades AUR automáticos ou instalação automática de dependências AUR.
  Para instalação local, não pode haver upgrades oficiais pendentes nas
  bases e dependências de execução precisam estar instaladas.
- O artefato pode conter o executável com o nome do pacote (ou sem o
  sufixo `-bin`), manuais, documentação/licença ou fontes TTF/OTF. Serviços,
  hooks, caminhos fora da lista, links, dispositivos, permissões elevadas
  e metadados de substituição são rejeitados. O auxiliar verifica o SHA-256
  dos bytes recebidos, inspeciona o conteúdo com limites e remonta o tar
  com cabeçalhos seguros para o pacman. Metadados auxiliares do pacote
  original não são passados adiante. Isso não prova que o programa ou a
  fonte são confiáveis ou adequados para redistribuição.
- Recuse a operação antes da confirmação quando não estiver de acordo.
  A aplicação não encerra o pacman depois da autorização. Resultados
  parcialmente concluídos não recebem rollback de pacotes; os backups
  continuam sendo de preferências do KDE, não do sistema.

## Provas de aceitação

Em 27/11/2026, o PKGBUILD foi construído e instalado em convidados
Arch e CachyOS x86_64 com Plasma 6.8.3/Wayland. O agente KDE exibiu
autorizações separadas para pacman e artefato AUR. As provas incluíram
`otf-commit-mono 1.142-1` (commit `70313dc9d569d8c1c2fde417011a8d75eb5c3039`),
captura da instalação, reaplicação sem reinstalação e restauração da fonte.
Na prova cruzada final, o Arch consumiu o preset exportado da conta do
CachyOS e confirmou `cowsay 3.8.4-1` e `otf-commit-mono 1.142-1` antes de
aplicar a fonte. O aplicativo foi instalado pela primeira vez em cada
convidado já preparado nas etapas anteriores, sem reinstalar as distribuições.

No CachyOS, o teste inicial expôs o formato tabular do resumo do pacman e
a prioridade de `cachyos-extra-v3/dos2unix` sobre `extra/dos2unix`. A
implementação passou a conferir as variantes de tabela e a bloquear alvos
encobertos por repositórios prioritários. `extra/cowsay` foi usado como
alvo comum na prova final.

A suíte local passou com 58 testes. As provas reais cobriram o caminho
de instalação nova dos programas, a reaplicação e a recuperação. A inclusão
de atualizações pendentes na prévia e a recusa de perguntas de troca de
pacote foram exercitadas com dados simulados.

`tests/test_programs.py` simula inventário, transações, confirmação por fase,
falhas e arquivos sintéticos. Para integração, em uma VM descartável,
construa e instale [o pacote nativo](../../packaging/README.md), prepare as
ferramentas AUR e abra uma sessão KDE Wayland. Os pacotes de teste `cowsay`
e `otf-commit-mono` devem estar ausentes do convidado antes da prova.

```bash
workspace=$(mktemp -d)
python experiments/packages/acceptance.py "$workspace"
```

O script abre a janela instalada e pede duas autenticações reais no
PolicyKit (não passa senha ao produto). Apenas os seletores nativos de
arquivo são substituídos por destinos temporários. Para reaproveitar a
captura da primeira VM, transfira `captured.json` e use `--input` na segunda.
