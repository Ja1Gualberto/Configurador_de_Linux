# Configurador de Linux

Projeto de uma aplicação de pós-instalação para capturar, revisar e reaplicar configurações por presets, com foco inicial em Arch Linux e CachyOS com KDE Plasma.

**Status:** etapa 0 iniciada, com ferramenta de preparação de VMs e testes isolados. A aplicação ainda não foi implementada; as etapas 1 e 2 dependem da validação real Arch/KDE e CachyOS/KDE.

- [Preparar o laboratório QEMU](experiments/vms/README.md).
- [Matriz, resultados e pendências da etapa 0](docs/validation/ETAPA_0.md).
- Testes do laboratório: `python -m unittest discover -s tests -v` (Python 3.11+).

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
├── experiments/   # Provas técnicas da etapa 0
├── src/           # Futuro código da aplicação
├── tests/         # Futuros testes automatizados
└── packaging/     # Futuro empacotamento e integrações de instalação
```

`experiments/vms/` contém o código do laboratório, `experiments/gui/` a prova isolada de GUI e `tests/` os testes. A estrutura interna da aplicação será criada depois da validação técnica.

Presets pessoais, backups, logs, pacotes offline e imagens de VMs devem permanecer fora deste repositório. A aplicação não instalará o Linux nem fará backup geral de arquivos pessoais.
