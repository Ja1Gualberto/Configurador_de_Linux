# Configurador de Linux

Projeto de uma aplicação de pós-instalação para capturar, revisar e reaplicar configurações por presets, com foco inicial em Arch Linux e CachyOS com KDE Plasma.

**Status:** planejamento e organização inicial do repositório. A aplicação ainda não foi implementada; não há comandos de instalação, execução ou testes configurados.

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

As pastas contêm somente documentação de orientação. A estrutura interna será criada conforme as etapas forem autorizadas e as escolhas técnicas forem validadas.

Presets pessoais, backups, logs, pacotes offline e imagens de VMs devem permanecer fora deste repositório. A aplicação não instalará o Linux nem fará backup geral de arquivos pessoais.
