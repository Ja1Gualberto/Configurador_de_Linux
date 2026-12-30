# Configurador de Linux

Projeto de uma aplicação de pós-instalação para capturar, revisar e reaplicar configurações por presets, com foco inicial em Arch Linux e CachyOS com KDE Plasma.

**Versão 1.1.0:** captura, exporta, aplica e recupera preferências (incluindo painéis, widgets, regras de janelas, monitores, áudio e telas de bloqueio e login, com os [limites documentados](docs/validation/ETAPA_5.md)), e instala programas selecionados via pacman e, na cobertura documentada, via yay/AUR. O foco é Arch Linux e CachyOS com Plasma 6/Wayland x86_64.

## Instalar e abrir o configurador

**Jeito simples (CachyOS ou Arch com KDE):** baixe o projeto (no GitHub,
**Code → Download ZIP**), extraia e dê dois cliques em **Abrir Configurador**.
Na primeira vez abre uma janela que pede sua senha e instala o programa; depois
ele abre direto, por esse arquivo ou pelo menu de aplicativos.

Para instalar programas de um preset, construa e instale o
[pacote nativo](packaging/README.md), que inclui o lançador
`configurador-linux` e as ações PolicyKit. A GUI deve rodar como usuário comum.

Para testar a interface a partir do checkout, sem instalar as integrações
administrativas, use na raiz do projeto com Python 3.11+ e PySide6 6.6+ da série 6:

```bash
PYTHONPATH=src python -m configurador_linux
```

1. Confira a distribuição, a sessão, as ferramentas e os avisos no diagnóstico.
2. Selecione preferências (cores, fontes, papel de parede, painéis, monitores, áudio etc.) ou programas. Os programas instalados por você já vêm marcados; as dependências ficam ocultas até você pedir, e as preferências começam desmarcadas. O papel de parede selecionado vai dentro do preset. Para pacotes externos, confirme AUR somente se conhece a procedência.
3. Revise os valores, os programas e a miniatura da imagem, quando houver. Confirme a revisão e escolha um **arquivo `.json` novo** para exportar.

O preset contém apenas a seleção. Temas e fontes são referenciados pelo valor local; as imagens de papel de parede selecionadas, do sistema ou do usuário, vão dentro do manifesto. A ferramenta não publica o arquivo.

Para aplicar, use **Importar para aplicar…**, selecione preferências, gere a
prévia e autorize individualmente as mudanças. O relatório indica o backup
privado, que pode ser aberto em **Recuperar backup…**. Veja os
[limites da aplicação e da recuperação](docs/validation/ETAPA_2.md).

Para instalar programas, inclua-os na seleção (há um botão para marcar todos). Acima de
200 programas, a instalação é dividida em lotes, cada um com sua própria autorização.
A GUI mostra o lote oficial
do pacman e, no AUR, separa revisão da receita, construção sem root e
autorização do artefato. Após verificar os programas selecionados, a GUI
pode gerar a prévia das preferências. Consulte os
[limites da primeira versão](docs/validation/ETAPA_3.md).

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
├── README.md
├── AGENTS.md
├── CLAUDE.md
├── REQUISITOS.md
├── PLANEJAMENTO.md
├── PLANO_DE_IMPLEMENTACAO.md
├── docs/          # Documentação complementar
├── experiments/   # Laboratório e provas de aceitação em VMs
├── src/           # Aplicação de captura
├── tests/         # Testes isolados do produto e do laboratório
└── packaging/     # Futuro empacotamento e integrações de instalação
```

`experiments/gui/` contém a prova isolada da etapa 0; a interface do produto está em `src/configurador_linux/gui.py`.

Os presets mantidos junto do projeto ficam em [`presets/`](presets/), com as imagens de papel de parede dentro do próprio arquivo, e aparecem na **Galeria de presets** da interface. Backups, logs, segredos, pacotes offline e imagens de VMs devem permanecer fora deste repositório. A aplicação não instalará o Linux nem fará backup geral de arquivos pessoais.
