# Etapa 0 — registro de validação técnica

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
| ISO baixada e hash verificado | Pendente | Pendente |
| Instalação persistente | Pendente | Pendente |
| Versão do Plasma/Qt/Python | A registrar no convidado | A registrar no convidado |
| Sessão gráfica | A registrar no convidado | A registrar no convidado |
| Repositórios | A registrar no convidado | A registrar no convidado |
| Snapshot baseline pós-instalação | Pendente | Pendente |

## Provas obrigatórias antes de avançar

Para **cada** distribuição, registrar versões, procedimento, resultado e limites:

1. Abrir GUI PySide6 como usuário comum; tarefa em segundo plano, progresso,
   falha controlada e pergunta de decisão, mantendo a janela responsiva.
2. Investigar cores, ícones, fontes e wallpaper com ferramentas KDE; delimitar
   exatamente as chaves/APIs suportáveis. Não tratar KConfig como INI genérico.
3. Capturar → backup → aplicar → verificar → reaplicar → restaurar; registrar
   eventual necessidade de reiniciar aplicativos ou iniciar outra sessão.
4. Instalar pacote de repositório com autorização administrativa restrita pela
   GUI/PolicyKit, sem executar GUI/núcleo como root.
5. Investigar yay/AUR, revisão de PKGBUILD e arquivos executáveis, construção
   como usuário comum e limites de autenticação/elevação.

## Decisões ainda abertas

- Prova de GUI implementada em `experiments/gui/probe.py`; teste offscreen
  separado da validação real dos convidados. Diagnóstico somente leitura em
  `experiments/vms/guest_inventory.py`, sem usuário, hostname ou pasta pessoal.
- Teste offscreen aprovado no host com Python 3.14.10, PySide6 6.12.0 e Qt
  6.12.0, usando tarefa e decisões simuladas. Não confirma essas versões como
  mínimos nem valida a sessão KDE do convidado.

- Stack Python/PySide6 e cobertura mínima ainda **não confirmadas**.
- Preferências candidatas: cores, ícones, fontes e wallpaper; nenhuma aprovada
  como suporte real antes das provas.
- Nenhum componente privilegiado foi instalado pelo projeto.
- Etapa 0 em preparação; etapas 1 e 2 aguardam o gate técnico.
- Testes unitários do laboratório não equivalem a integração Arch/KDE ou
  CachyOS/KDE, nem atendem sozinhos aos critérios CA-01 a CA-14.
