<img src="src/configurador_linux/icon.svg" alt="Logo do Configurador de Linux" width="140">

# Configurador de Linux

Projeto de uma aplicação de pós-instalação para capturar, revisar e reaplicar configurações por presets, com foco inicial em Arch Linux e CachyOS com KDE Plasma.

**Versão 1.1.0:** captura, exporta, aplica e recupera preferências (incluindo painéis, widgets, regras de janelas, monitores, áudio e telas de bloqueio e login, com os [limites documentados](docs/validation/ETAPA_5.md)), e instala programas selecionados via pacman e, na cobertura documentada, via yay/AUR. O foco é Arch Linux e CachyOS com Plasma 6/Wayland x86_64.

**[⬇ Baixar o projeto (ZIP)](https://github.com/Ja1Gualberto/Configurador_de_Linux/archive/refs/heads/main.zip)** · depois de extrair, dê dois
cliques em **Abrir Configurador** ([passo a passo](#instalar-e-abrir-o-configurador)).
O repositório é privado: o link só funciona com uma conta que tenha acesso.

![Tela inicial do Configurador de Linux](docs/images/inicio.png)

| Selecionar o que salvar | Galeria de presets |
|---|---|
| ![Tela de seleção](docs/images/selecao.png) | ![Galeria de presets](docs/images/galeria.png) |
| **Aplicar um preset** | **Instalar programas** |
| ![Tela de aplicação](docs/images/aplicar.png) | ![Tela de instalação de programas](docs/images/instalar.png) |

## Instalar e abrir o configurador

**Instalador pronto:** em [Releases](https://github.com/Ja1Gualberto/Configurador_de_Linux/releases/latest), baixe
`Configurador-de-Linux-<versão>.tar.gz`, extraia e dê dois cliques em
**Instalar Configurador** (no KDE, escolha **Executar**). Não precisa construir
nada: uma janela mostra o que será instalado, inclusive o Python ou outra
dependência que faltar, pede a senha e abre o programa no final. Cada instalador vale para a versão do Python com que foi gerado.

**A partir do código (CachyOS ou Arch com KDE):**

1. [Baixe o ZIP do projeto](https://github.com/Ja1Gualberto/Configurador_de_Linux/archive/refs/heads/main.zip) e extraia.
2. Dê dois cliques em **Abrir Configurador** e, se o KDE perguntar, escolha **Executar**.
3. Na primeira vez abre uma janela de terminal: confirme, digite sua senha e
   aceite a instalação. O programa abre em seguida.

Depois disso ele abre direto, por esse arquivo ou pelo menu de aplicativos. Se a
pasta tiver uma versão diferente da instalada, o mesmo clique oferece instalá-la.
Atualize o sistema antes (`sudo pacman -Syu`) se o pacman não encontrar pacotes.

Para instalar à mão, veja o [pacote nativo](packaging/README.md), que inclui o
lançador `configurador-linux` e as ações PolicyKit. A interface roda como
usuário comum. Para testá-la a partir do checkout, sem instalar as integrações
administrativas (e, portanto, sem instalar programas), use Python 3.11+ e
PySide6 6.6+ da série 6:

```bash
PYTHONPATH=src python -m configurador_linux
```

Para remover o programa, use **Desinstalar…** no menu lateral. Ele pede duas
confirmações e permite apagar também as dependências que nenhum outro programa
usa. Presets, backups e configurações já aplicadas são mantidos.

## Como usar

Ao abrir, uma tela de carregamento mostra o diagnóstico do computador. A tela
inicial tem um menu lateral recolhível, um resumo do sistema e o diagnóstico.
Comparação com referência e histórico Git ficam em **Avançado**.

### Salvar um preset

1. Clique em **Salvar novo preset**. Os programas que você instalou já vêm
   marcados; as dependências ficam ocultas até você pedir, e as preferências
   começam desmarcadas. Há opções para marcar tudo ou uma seção inteira.
2. Para pacotes externos, confirme AUR somente se conhece a procedência.
3. Revise os valores, dê um nome ao preset e exporte. O nome vira o nome do
   arquivo; se já existir, recebe um número (`nome1.json`, `nome2.json`…).

O preset contém apenas a seleção. Temas e fontes são referenciados pelo nome, e
os arquivos deles não vão junto; as imagens de papel de parede selecionadas vão
dentro do preset. A ferramenta não publica o arquivo.

### Aplicar um preset

Escolha um preset na **Galeria de presets**, que mostra uma prévia e a descrição
de cada um, ou use **Importar para aplicar…**. Na tela de aplicação, marque
preferências, programas ou ambos, com um botão para marcar cada grupo. Nada muda
antes da sua autorização.
O botão **Adicionar preset…** da galeria guarda uma cópia de um arquivo seu em
`~/.local/share/configurador-linux/presets/`, e ele passa a aparecer nela.

Também é na galeria que se atualiza um preset: **Atualizar**
em um dos cartões, ou **Atualizar arquivo…** para um `.json`
salvo fora dela. Você revisa as diferenças antes de substituir o arquivo.

- **Mirrors:** antes da primeira instalação de cada preset, a mesma autorização
  escolhe os mirrors mais rápidos (`cachyos-rate-mirrors` no CachyOS,
  `reflector` no Arch). As listas anteriores ficam guardadas; se a escolha
  falhar, são mantidas e a instalação segue.
- **Programas:** acima de 200, a instalação é dividida em lotes, cada um com sua
  própria autorização. A tela mostra o que será instalado, o que já existe e o
  que precisa de atenção.
- **Pacman:** quando há mais de um provedor para uma dependência, vale a opção
  padrão dele. Um programa em conflito com algo instalado fica de fora, sem
  remover nada, e os demais seguem.
- **AUR:** revisão da receita, construção sem root e autorização do artefato são
  etapas separadas. Várias receitas ficam fora da [cobertura](docs/validation/ETAPA_3.md).
- **Preferências:** ficam bloqueadas enquanto houver programa marcado e não
  confirmado. Se algum não puder ser instalado, aplique as preferências em uma
  segunda passada, sem programas marcados.

A aplicação das preferências gera um backup privado, que pode ser aberto em
**Recuperar backup…**. A instalação de programas não tem reversão automática.
Veja os [limites da aplicação e da recuperação](docs/validation/ETAPA_2.md).

## Preset incluído: workLab

[`presets/workLab.json`](presets/workLab.json) traz preferências e 1664
programas de um ambiente CachyOS com KDE Plasma e três monitores. Ele foi testado
em uma VM CachyOS com um monitor, antes da retirada do Blender da lista. Fora do
computador de origem, espere o seguinte:

- programas externos (VS Code, Chrome, AnyDesk, Figma, Antigravity, Unity Hub)
  não são instalados, e pacotes de origem desconhecida podem ficar de fora;
- `cachyos-gnome-settings` conflita com as configurações do KDE;
- o esquema de cores `CosmicCustomDark` precisa ser copiado à parte para
  `~/.local/share/color-schemes/`;
- disposição dos monitores e dispositivos de áudio dependem do mesmo hardware;
  painéis de telas inexistentes ficam de fora.

## Preset incluído: workerlabv2

[`presets/workerlabv2.json`](presets/workerlabv2.json) vem de um Arch Linux com KDE Plasma
e traz preferências, papel de parede e 78 programas. Em uma VM Arch, os 63 dos
repositórios ficaram instalados; os 15 externos (VS Code, Chrome, Zen e outros)
não são instalados. Áudio, disposição dos monitores, navegador padrão e o tema de
ícones Papirus dependem de itens que o destino precisa ter.

## Desenvolvimento e validação

- [Preparar o laboratório QEMU](experiments/vms/README.md).
- [Matriz, resultados e limites da etapa 0](docs/validation/ETAPA_0.md).
- [Cobertura, formato e validação da etapa 1](docs/validation/ETAPA_1.md).
- [Histórico, perfis e terminal (etapa 4)](docs/validation/ETAPA_4.md).
- [Módulos adicionais e seus limites (etapa 5, em andamento)](docs/validation/ETAPA_5.md).
- [Desenvolvimento e empacotamento Python](src/README.md).
- Testes isolados do produto e do laboratório: `python -m unittest discover -s tests -v`.

## Documentação

- [Requisitos](REQUISITOS.md): escopo e decisões confirmadas.
- [Planejamento técnico](PLANEJAMENTO.md): arquitetura e tecnologias propostas.
- [Plano de implementação](PLANO_DE_IMPLEMENTACAO.md): etapas, entregas e critérios de conclusão.
- [Esquema de pastas](docs/ESTRUTURA.md): organização atual e estrutura interna prevista.
- [Orientações de contribuição](AGENTS.md): segurança, verificações e política de commits.

## Organização inicial

```text
.
├── Abrir Configurador.desktop  # Instala e abre com dois cliques
├── PKGBUILD       # Pacote nativo
├── README.md
├── AGENTS.md
├── CLAUDE.md
├── REQUISITOS.md
├── PLANEJAMENTO.md
├── PLANO_DE_IMPLEMENTACAO.md
├── docs/          # Documentação complementar
├── experiments/   # Laboratório e provas de aceitação em VMs
├── presets/       # Presets incluídos no projeto
├── src/           # Aplicação
├── tests/         # Testes isolados do produto e do laboratório
└── packaging/     # Integrações de instalação e o lançador
```

`experiments/gui/` contém a prova isolada da etapa 0; a interface do produto está em `src/configurador_linux/gui.py`.

Os presets mantidos junto do projeto ficam em [`presets/`](presets/), com as imagens de papel de parede dentro do próprio arquivo, e aparecem na **Galeria de presets** da interface. Backups, logs, segredos, pacotes offline e imagens de VMs devem permanecer fora deste repositório. A aplicação não instalará o Linux nem fará backup geral de arquivos pessoais.
