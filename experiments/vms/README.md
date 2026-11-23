# Laboratório QEMU — etapa 0

Ferramenta de preparação do laboratório, **não um instalador do produto**.
Utiliza Python 3.11+ (biblioteca padrão), QEMU com interface GTK, KVM e OVMF.
No Arch/CachyOS, os pré-requisitos do host são `qemu-desktop` e `edk2-ovmf`.
A instalação desses pacotes e atualizações do host exigem autorização própria.

## Preparar

Executar como usuário comum, na raiz do projeto:

```bash
python experiments/vms/lab.py prepare arch
python experiments/vms/lab.py prepare cachyos
python experiments/vms/lab.py download arch
python experiments/vms/lab.py download cachyos
```

O armazenamento padrão é `~/.local/share/configurador-linux-lab`, com modo
700, fora do repositório. Há dois discos QCOW2 expansíveis de 40 GiB e cópias
individuais das variáveis UEFI. Não são usados discos físicos ou pastas
compartilhadas. A rede é NAT de usuário, sem bridges ou serviços do host.
O NAT permite conexões de saída; não é um isolamento completo de rede.
SSH é encaminhado apenas em loopback: porta 2222 para Arch, 2223 para CachyOS;
isso **não instala ou habilita SSH nos convidados**.

As URLs e hashes foram obtidos das páginas oficiais em 17/11/2026:

- [Arch — downloads](https://archlinux.org/download/), ISO 2026.11.01.
- [CachyOS — downloads](https://cachyos.org/download/), Desktop 260809.
- As fontes exatas dos SHA-256 estão em `IMAGES` no script.

Downloads interrompidos permanecem em `.part`; somente o arquivo cujo
SHA-256 confere pode ser iniciado. A verificação é de integridade com hash
publicado por HTTPS; **assinaturas PGP ainda não são verificadas pelo script**.
Um hash não estabelece sozinho confiança na origem. ISOs mais novas exigem
revisar a fonte oficial e atualizar URL/hash juntos, nunca ignorar divergências.

## Iniciar e instalar os convidados

```bash
python experiments/vms/lab.py run arch --installer
```

O comando mantém a VM aberta e consome 4 GiB de RAM e duas CPUs virtuais.
Instalar Arch e KDE apenas no disco virtual. Desligar o convidado antes de
iniciar a segunda VM:

```bash
python experiments/vms/lab.py run cachyos --installer
```

Escolher KDE Plasma no instalador CachyOS. **Criar o disco e abrir a ISO não
significa que o sistema já está instalado.** O script não automatiza instalação,
particionamento, contas de convidados ou autenticação. Nunca fornecer discos
físicos ao QEMU. Não reutilizar senhas ou dados pessoais nos ambientes de teste.

Durante a preparação interativa, credenciais exclusivas do convidado podem ser
guardadas em `guest-credentials.json`, na pasta privada da respectiva VM, com
modo 600. Nunca incluir esse arquivo em commits, presets ou relatórios.

Depois da instalação, iniciar sem `--installer`. Antes das provas que alteram
o convidado, desligá-lo e criar a baseline:

```bash
python experiments/vms/lab.py snapshot arch
python experiments/vms/lab.py snapshot cachyos
```

A baseline inclui snapshot interno do disco e uma cópia das variáveis UEFI;
o script recusa substituir uma baseline existente. Não é snapshot da RAM nem
prova de que o ambiente está pronto. A recuperação do snapshot ainda é manual,
offline, e deve restaurar o par disco/UEFI, não somente um deles.

## Acesso e controle

### Acesso automatizável às ISOs live

A ISO oficial Arch possui cloud-init. O inventário da ISO CachyOS Desktop
260809 também contém cloud-init (26.1-1); seu funcionamento deve ser confirmado
no boot. Opcionalmente preparar um seed NoCloud
FAT com **somente uma chave pública nova e exclusiva do laboratório**:

```bash
python experiments/vms/lab.py seed arch
python experiments/vms/lab.py run arch --installer --cloud-init
```

Para preparar o seed CachyOS, substituir `arch` por `cachyos`; as chaves são
individuais por VM. **No boot CachyOS investigado, o acesso por cloud-init não
foi confirmado**; criar o seed não significa que o convidado o aplicou.

Requer `mformat`/`mcopy` (mtools) e `ssh-keygen`, já disponíveis no host inspecionado.
A chave privada fica somente na subpasta da respectiva VM no laboratório,
sem senha, sob a pasta privada. Não a reutilizar ou publicar. O seed solicita
acesso root **ao live convidado**, não executa instalação nem administra o
host. A GUI do produto continuará proibida como root. A integração cloud-init
deve ser verificada no boot real em cada distribuição.

Depois do boot, autenticar usando o arquivo de chave exclusivo e registrar a
chave do servidor em um `known_hosts` próprio do laboratório. Nunca desabilitar
a verificação de chave SSH para contornar divergências. Antes de instalar o
convidado, conferir que o acesso é à VM descartável esperada.

### Operações QMP

```bash
python experiments/vms/lab.py status arch
python experiments/vms/lab.py shutdown arch
```

`shutdown` solicita desligamento por ACPI, sem forçar encerramento. Se o
convidado não atender, desligá-lo pela sua interface; não interromper transações.
Um lock mantém somente uma VM em execução **pelo script**. Iniciar QEMU
manualmente contorna esse lock; não fazê-lo durante as provas.

Sockets QMP/serial ficam na pasta privada de cada VM. São interfaces de controle
locais, não endpoints de rede. O caminho não pode conter links simbólicos,
vírgulas ou ultrapassar o limite de sockets Unix.

### Diagnóstico das ISOs live

Se a sessão live falhar, há um modo **exclusivo do laboratório** (`arch` ou
`cachyos`):

```bash
python experiments/vms/lab.py run cachyos --installer --debug-console
```

Ele extrai apenas kernel/initramfs de caminhos fixos da ISO verificada e inicia
o live em modo texto, sem copiar a ISO para RAM. Abre um shell administrativo
no socket serial privado, apenas para diagnosticar/provisionar o convidado.
Inibe o assistente interativo `systemd-firstboot` nessa inicialização do live.
**Não usar com dados pessoais ou fora da VM descartável.** Não é mecanismo de
autorização do produto e não valida PolicyKit. A GUI e construção AUR continuam
obrigatoriamente como usuário comum.

O modo exige `bsdtar`, já disponível no host. Não altera a ISO, o kernel do host
ou serviços do host. Não é permitido sem `--installer`. O acesso serial/QMP
é local à pasta privada do lab.

A função auxiliar de teclado apenas produz eventos; o controlador PS/2 pode
descartar uma sequência enviada em lote. Na preparação interativa, cadenciar
os eventos e verificar o foco/campos antes de confirmar. Nunca registrar texto
ou eventos contendo credenciais. A automação do instalador do convidado não
integra os recursos do produto.

## Verificação do código

```bash
python -m unittest discover -s tests -v
git diff --check
```

Os testes usam arquivos sintéticos em diretórios temporários e comandos
simulados. Não iniciam VMs, não instalam pacotes e não validam KDE real.
