# Etapa 0 — registro de validação técnica

**Aprovada em 26/11/2026 para Arch Linux e CachyOS x86_64 com KDE Plasma
Wayland.** As duas VMs demonstraram os fluxos críticos do plano. A próxima
entrega é a base da aplicação e a captura gráfica de preferências (etapa 1).

## Escopo autorizado

O usuário solicitou as etapas **0, 1 e 2** e a criação das VMs. Os pré-requisitos
QEMU/UEFI foram instalados pelo próprio usuário no host. Não iniciar a arquitetura
do produto ou declarar as etapas 1/2 concluídas antes de aprovar os fluxos críticos
em ambos os convidados, conforme o planejamento.

## Infraestrutura verificada em 17/11/2026

- Host: CachyOS x86_64; isto **não valida CachyOS/KDE como convidado**.
- QEMU e qemu-img: 11.1.3; KVM acessível ao usuário comum.
- Firmware: OVMF em `/usr/share/edk2/x64/`.
- Discos preparados: Arch e CachyOS, QCOW2 expansível de 40 GiB cada.
- RAM/CPU por VM: 4 GiB / 2 vCPUs, uma VM de cada vez.
- Dados externos: `~/.local/share/configurador-linux-lab`, fora do Git.
- Ferramenta e procedimentos: [laboratório QEMU](../../experiments/vms/README.md).
- Smoke de virtualização: VM Arch sem sistema iniciou o firmware OVMF com
  interface GTK; QMP retornou `running` e o processo foi encerrado após a
  inspeção, sem instalação ou transação em andamento. Isso valida somente a
  inicialização do QEMU/KVM/UEFI, não Arch/KDE.

## Matriz de convidados

| Campo | Arch + KDE | CachyOS + KDE |
| --- | --- | --- |
| ISO selecionada | Arch 2026.11.01 | CachyOS Desktop 260809 |
| Arquitetura proposta | x86_64 | x86_64, CPU host para extensões necessárias |
| ISO baixada e hash verificado | Sim; retomado após reinício do servidor | Sim |
| Instalação persistente | Boot pelo disco virtual confirmado (kernel 7.3.5-arch1-1, ext4) | Boot pelo disco virtual confirmado (kernel 7.3.4-1-cachyos, Btrfs `@`) |
| Versão do Plasma/Qt/Python | 6.8.3 / 6.12.0 / 3.14.10 | 6.8.3 / 6.12.0 / 3.14.10 |
| Sessão gráfica | KDE Wayland ativa na conta de teste | KDE Wayland ativa na conta de teste |
| Repositórios | `core`, `extra` | `cachyos-v3`, `cachyos-extra-v3`, `cachyos-core-v3`, `cachyos`, `core`, `extra`, `multilib` |
| Snapshot baseline pós-instalação | Criado offline após o primeiro boot | Criado offline após o primeiro boot |

### Investigação do live CachyOS (ainda não aprovado)

- Boot normal chegou ao live e a um terminal de login, mas a sessão gráfica
  apresentou tela preta. Causa ainda não estabelecida.
- `cloud-init` 26.1-1 consta no inventário da ISO. Anexar um seed NoCloud não
  bastou para autenticar por chave como root; não declarar essa integração pronta.
- Um modo texto/console serial, sem `copytoram`, está em investigação para
  diagnosticar o convidado sem alterar o host.
- No boot de diagnóstico, `systemd-firstboot` ficou em inicialização e reteve
  a subida de serviços (incluindo SSH, D-Bus e logind). Interromper apenas esse
  assistente no live descartável liberou os serviços. O modo de diagnóstico
  passou a informar `systemd.firstboot=off`; isso não altera o host nem é uma
  solução de autenticação do produto.
- Acesso SSH como `liveuser` confirmado após provisionar uma chave pública
  exclusiva pelo console. Chave do servidor conferida no console e armazenada
  em `known_hosts` próprio, preservando o registro do boot anterior.
- Diagnóstico real do live: Python 3.14.6, Qt 6.11.1, Plasma Workspace 6.7.4;
  repositórios `cachyos`, `core`, `extra`, `multilib`; yay/PySide6 ausentes.
  A sessão via SSH era `tty`, não uma validação da sessão KDE.
- Após liberar a inicialização e subir `graphical.target`, a sessão de
  `liveuser` apresentou desktop KDE e o aplicativo CachyOS Hello. `loginctl`
  confirmou `Desktop=KDE`, `Type=wayland`, `State=active`. Isso valida apenas
  acesso ao live, não instalação persistente nem o ciclo de configurações.
- Instalação persistente iniciada pelo Calamares oficial: Plasma Desktop,
  Limine e Btrfs, somente no disco virtual vazio de 40 GiB (`/dev/vda` no
  convidado). Conta sintética própria; credenciais privadas fora do repositório.
  O Calamares apresentou conclusão sem erro e as partições foram conferidas.
- Instrumentação inicial do convidado: chave pública na home da conta de teste,
  respeitando o subvolume Btrfs `@home`, e SSH habilitado no sistema instalado.
  Chave pública do servidor conferida pelo console; volumes desmontados ao final.
- Antes do primeiro boot, `limine.conf` e `etc/default/limine` foram inspecionados
  com volumes montados somente para leitura: não continham `systemd.debug_shell`
  nem parâmetros `archisobasedir`. O console administrativo do live não foi
  incorporado a essas configurações do sistema instalado.
- A identificação precisa priorizar `/etc/os-release`: na instalação CachyOS,
  ele declara `ID=cachyos`, enquanto `/usr/lib/os-release` mantém `ID=arch`.
  Consultar somente o segundo arquivo classificaria incorretamente o ambiente.
- O inventário **da ISO**, não de instalação validada, informa Plasma Workspace
  6.7.4, Python 3.14.6, KConfig 6.28.0 e kernel linux-cachyos 7.1.6.

### Primeiro boot do CachyOS instalado (23/11/2026)

- Iniciado sem ISO, com raiz em `/dev/vda2[/@]` e sessão Plasma Wayland
  ativa (`loginctl`). Nenhum parâmetro de diagnóstico do live estava em uso.
- O UFW do convidado bloqueava o SSH. A regra limita a origem a `10.0.2.2`
  e o destino a `22/tcp`; o encaminhamento do QEMU continua apenas em
  `127.0.0.1`. O firewall do host não foi alterado.
- O acesso por chave com verificação estrita funcionou como usuário comum.
  Ferramentas KDE, pacman e pkexec presentes; PySide6 e yay ainda ausentes.
- Desligado normalmente pelo systemd do convidado; snapshot `baseline`
  criado offline com cópia das variáveis UEFI. Provas funcionais ainda pendentes.

### Preparação do Arch (23/11/2026)

- A tentativa de boot pelo firmware terminou em PXE, sem iniciar a ISO.
  O boot direto com kernel e initramfs extraídos da mesma ISO oficial
  verificada chegou ao shell serial do live. Confirmados `ID=arch`, KVM e a
  ISO montada somente para leitura antes de tocar no disco virtual.
- O assistente `systemd-firstboot` também reteve serviços no live Arch,
  mesmo com `systemd.firstboot=off`. Após parar o assistente nessa sessão,
  o SSH funcionou com chave exclusiva e identidade do servidor conferida no
  console. O lançador passou a usar uma máscara explícita apenas no boot de
  diagnóstico; a nova opção ainda não foi exercitada em outro boot real.
- `pacstrap` instalou Plasma, gerenciador de login e `pyside6` no único disco
  gravável do convidado, antes vazio, de 40 GiB. A configuração parou ao
  habilitar a unidade incorreta `plasma-login-manager.service`.
- O pacote fornece `plasmalogin.service`. A preparação foi retomada a partir
  desse ponto, sem reinstalar pacotes nem reparticionar. O sistema iniciou
  com systemd-boot sem ISO, com raiz em `/dev/vda2` (ext4) e acesso SSH
  verificado por chave como usuário comum.
- Login gráfico confirmado em `loginctl` (`Desktop=KDE`, `Type=wayland`,
  `State=active`). PySide6 6.12.0, ferramentas KDE, pacman e pkexec presentes;
  yay ausente. Snapshot criado após desligamento normal pelo systemd.

### Prova gráfica em sessão real

| Checagem | Arch + KDE Wayland | CachyOS + KDE Wayland |
| --- | --- | --- |
| Abrir a prova PySide6 como usuário comum | Aprovada, PySide6 6.12.0 | Aprovada, PySide6 6.12.0 |
| Recusar a execução | A tarefa não iniciou | A tarefa não iniciou |
| Progresso e janela responsiva | Janela movida durante o progresso; chegou a 100% | Janela movida durante o progresso; chegou a 100% |
| Erro controlado | Aviso exibido na falha simulada perto de 40% | Aviso exibido na falha simulada perto de 40% |
| Cancelar e fechar | Botão cancela; fechar durante a tarefa pede cancelamento e a janela pode ser fechada depois | Mesmo comportamento confirmado |

Foi exercitado o [protótipo de GUI](../../experiments/gui/README.md);
as tarefas da prova são simuladas, não operações de configuração ou pacotes.

### Provas de preferências no Arch + KDE Wayland

- Cores: como usuário comum, o esquema efetivo inicial era `BreezeLight`,
  embora `General/ColorScheme` não estivesse escrito. Fiz backup privado de
  `kdeglobals`, apliquei `BreezeDark` na sessão e verifiquei o esquema em
  `plasma-apply-colorscheme --list-schemes` e `kreadconfig6`. Reaplicar não
  mudou os bytes. Restaurei `BreezeLight`, conferi o estado efetivo e a
  igualdade byte a byte com o backup. Não inspecionei todos os aplicativos
  já abertos nem fiz logout durante a prova.
- Ícones e fonte: `Icons/Theme` e `General/font` foram lidos e escritos via
  KConfig em área temporária, com preservação de outra chave e restauração.
  A prova visual posterior está registrada na rodada de 26/11.
- Wallpaper: a API D-Bus `wallpaper(uint)` respondeu para a tela 0 com
  `wallpaperPlugin=org.kde.image` e `Image` vazio; `kreadconfig6` também não
  encontrou a chave local `Image`. O ciclo de escrita e retorno ao padrão
  foi exercitado depois nas duas distribuições, conforme abaixo.
- Procedimento isolado e limites: [provas KDE](../../experiments/kde/README.md).

### Provas de preferências no CachyOS

- A mesma prova em arquivo sintético passou para ícones e fonte geral na VM
  instalada. Nesse primeiro ensaio as preferências reais não foram escritas.
- A preparação de `pyside6` para a prova gráfica foi concluída com atualização
  completa apenas no convidado. A GUI foi testada após reiniciar no kernel
  7.3.5-2-cachyos. Isso não conta como prova de autorização via PolicyKit.
- Cores: na sessão real, com backup privado de `kdeglobals`, confirmei
  `BreezeLight` → `BreezeDark` tanto pelo esquema efetivo quanto pela chave
  KConfig. A segunda aplicação não alterou o arquivo. A restauração foi
  confirmada pelo esquema efetivo e pela igualdade byte a byte com o backup.
  Não inspecionei todos os aplicativos abertos nem fiz logout durante a prova.

### Papel de parede na sessão real

| Cenário | Arch + KDE Wayland | CachyOS + KDE Wayland |
| --- | --- | --- |
| Aplicação via `plasma-apply-wallpaperimage` | Imagem local Altai, conferida no D-Bus e na tela | Imagem local CachyOS Moon, conferida no D-Bus e na tela |
| Reaplicação | Mapa D-Bus da tela 0 inalterado | Mapa D-Bus da tela 0 inalterado |
| Volta ao padrão | `setWallpaper` com `Image` vazio; mapa e imagem inicial conferidos | `setWallpaper` com `Image` vazio; mapa e imagem inicial conferidos |

Os dois testes foram executados como usuário comum, com backup privado da
configuração do Plasma, sem reiniciar a sessão. A transição visual do Arch
terminou depois de o D-Bus já mostrar o estado restaurado. Só foi validado o
plugin `org.kde.image` com uma tela e estado original padrão: não foi comprovada
igualdade byte a byte do arquivo, persistência após nova sessão ou recuperação
de outro plugin, imagem personalizada ou múltiplas telas.

## Validação final nas VMs

### Rodada de 26/11/2026 — Arch instalado

- **Autorização pela GUI:** em Plasma Wayland, um botão PySide6 executado
  como usuário comum chamou `pkexec --disable-internal-agent`. A ação de
  laboratório exigia `auth_admin` na sessão ativa e apontava para um auxiliar
  de propriedade de root. O auxiliar recusava argumentos e só permitia instalar
  `extra/tree` com pacman. Cancelar no agente KDE deixou o pacote ausente;
  autenticar instalou `tree 2.3.2-1`, confirmado com `pacman -Q`.
- **Ícones e fonte:** com backup de `kdeglobals`, apliquei `Icons/Theme` e
  `General/font` com `kwriteconfig6 --notify`. Abri uma janela Qt Wayland nova
  a cada leitura. `breeze-dark` mudou o nome efetivo mas não os pixels dos
  ícones examinados. Um tema local estático de teste, com um desenho próprio
  para `folder`, produziu a mudança visível. O texto de referência passou de
  Noto Sans 10 (77 px de largura) para Hack 18 (159 px). A segunda aplicação
  manteve os bytes do arquivo e o resultado renderizado. Após restaurar o
  backup, arquivo, ícones e fonte voltaram ao estado inicial.
- O teste visual cobre **aplicativos Qt recém-abertos**; não demonstra
  atualização imediata de todos os aplicativos já abertos nem do painel.
  O auxiliar privilegiado é uma instrumentação da VM, não uma interface
  genérica de instalação do produto.
- **AUR:** `yay 13.1.0` executado sem privilégios, a partir do binário
  upstream conferido com o SHA-256 do `yay-bin`. A consulta ao AUR indicou
  `otf-commit-mono 1.143-2`, mas `yay -G --aur` trouxe **1.142-1**, commit
  `70313dc9d569d8c1c2fde417011a8d75eb5c3039`. A revisão e a autorização
  foram para o commit obtido, não para a versão anunciada pela busca.
  O `PKGBUILD` copiava quatro fontes e uma licença, sem script de instalação.
  `makepkg` conferiu o SHA-256 da fonte e construiu o pacote como usuário
  comum. Após inspeção da lista de arquivos e de `.PKGINFO`, uma cópia do
  artefato foi protegida por root e teve seu hash reconferido. Uma ação
  PolicyKit separada, sem argumentos, autorizou pela GUI a instalação
  **somente dessa cópia**. `pacman -Qkk` verificou 11 entradas sem alteração
  e `fc-match` encontrou a fonte instalada.
- Um espelho retornou 404 ao preparar `base-devel` e `git`; nenhuma instalação
  ocorreu nessa tentativa. Uma atualização completa com `pacman -Syu` na VM
  resolveu a falha. O laboratório retirou as duas ações PolicyKit e os
  respectivos auxiliares após as provas e desligou o Arch normalmente.

### Rodada de 26/11/2026 — CachyOS instalado

- KDE Wayland ativo, kernel 7.3.5-2-cachyos, Plasma 6.8.3, Qt/PySide6
  6.12.0 e Python 3.14.10. `git` e `base-devel` já estavam instalados.
- **Ícones e fonte:** o estado inicial era `breeze-dark` e Noto Sans 10.
  A janela Qt exibiu o ícone de pasta do tema local e o texto em Hack 18
  (77 → 159 px). Reaplicar preservou o arquivo e o resultado visual. Após
  restaurar o backup, `kdeglobals` voltou aos bytes iniciais e a nova janela
  exibiu novamente o desenho, a fonte e a largura originais.
- **Pacote oficial:** recusar a ação no agente KDE manteve `tree` ausente.
  Autorizá-la pela GUI instalou `extra/tree 2.3.2-1`, confirmado com pacman.
- **AUR:** `yay 13.1.0` retornou a mesma divergência entre a consulta e o
  clone. O commit revisado foi conferido novamente nesta VM. A construção
  independente como usuário comum gerou um artefato com SHA-256 próprio.
  Após conferir conteúdo e hash da cópia protegida, autorizei a ação
  gráfica específica para `otf-commit-mono 1.142-1`. `pacman -Qkk`
  verificou 11 entradas sem alteração e `fc-match` encontrou CommitMono.
- As ações PolicyKit, os auxiliares temporários e a cópia protegida do pacote
  foram removidos. A VM foi desligada pelo systemd. Os snapshots `baseline`
  das duas distribuições foram preservados; os pacotes de teste permaneceram
  apenas nos discos dos convidados.

## Decisão para a etapa 1

- Adotar **Python 3 + PySide6/Qt Widgets** para a GUI. As versões testadas
  não estabelecem versões mínimas. A prova gráfica do laboratório está em
  `experiments/gui/probe.py`; os 29 testes isolados passaram, além das provas
  em sessões reais. Ainda não existe suíte do produto.
- Preferências candidatas: **esquema de cores local, tema de ícones local,
  fonte geral instalada e papel de parede**. Para o último, a evidência
  limita-se a `org.kde.image`, uma tela e retorno ao padrão. Catálogo de temas,
  todas as fontes do Plasma, múltiplas telas e persistência após logout não
  foram validados.
- Manter separados revisão da receita AUR, construção sem privilégios e
  autorização da instalação. O teste cobriu um pacote de dados sem dependências
  de construção adicionais nem scripts de instalação. A preparação manual de
  um artefato protegido e de auxiliares fixos **não** valida um instalador
  genérico, receitas com scripts ou `yay -S` não interativo.
