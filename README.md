# Configurador de Linux

Projeto de uma aplicação de pós-instalação para capturar, revisar e reaplicar configurações por presets, com foco inicial em Arch Linux e CachyOS com KDE Plasma.

**Status:** etapas 1 e 2 entregues. A interface captura, exporta, aplica e recupera preferências dentro da cobertura validada no Arch Linux e no CachyOS com Plasma 6/Wayland x86_64. O inventário de programas já pode ser exportado; a instalação é da etapa 3.

## Abrir o configurador

Na raiz do projeto, com Python 3.11+ e PySide6 6.6+ da série 6 disponíveis, execute como usuário comum:

```bash
PYTHONPATH=src python -m configurador_linux
```

1. Confira a distribuição, a sessão, as ferramentas e os avisos no diagnóstico.
2. Selecione cores, ícones, fonte geral, papel de parede ou programas. Nenhum item começa marcado. Para pacotes externos, confirme AUR somente se conhece a procedência.
3. Revise os valores, os programas e a miniatura da imagem, quando houver. Confirme a revisão e escolha um **arquivo `.json` novo** para exportar.

O preset contém apenas a seleção. Temas e fontes são referenciados pelo valor local; uma imagem estática elegível do sistema pode acompanhar o manifesto. A ferramenta não publica o arquivo.

Para aplicar, use **Importar para aplicar…**, selecione preferências, gere a
prévia e autorize individualmente as mudanças. O relatório indica o backup
privado, que pode ser aberto em **Recuperar backup…**. Veja os
[limites da aplicação e da recuperação](docs/validation/ETAPA_2.md).

- [Preparar o laboratório QEMU](experiments/vms/README.md).
- [Matriz, resultados e limites da etapa 0](docs/validation/ETAPA_0.md).
- [Cobertura, formato e validação da etapa 1](docs/validation/ETAPA_1.md).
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

Presets pessoais, backups, logs, pacotes offline e imagens de VMs devem permanecer fora deste repositório. A aplicação não instalará o Linux nem fará backup geral de arquivos pessoais.
