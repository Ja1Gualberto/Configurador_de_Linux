# Esquema de pastas do projeto

## 1. Status e referências

Este esquema detalha a organização proposta em [PLANEJAMENTO.md](../PLANEJAMENTO.md), respeitando [REQUISITOS.md](../REQUISITOS.md) e as etapas de [PLANO_DE_IMPLEMENTACAO.md](../PLANO_DE_IMPLEMENTACAO.md).

As pastas principais, seus documentos de orientação, o laboratório/diagnóstico em `experiments/vms/`, a prova em `experiments/gui/` e seus testes foram criados. A árvore abaixo é uma **proposta de evolução**, não uma relação de módulos ou funcionalidades do produto implementados. A stack permanece sujeita à validação da etapa 0. O [registro da validação](validation/ETAPA_0.md) acompanha os resultados.

Os documentos de referência e as instruções para agentes permanecem na raiz para preservar os caminhos existentes.

## 2. Estrutura prevista

```text
.
├── README.md
├── AGENTS.md
├── CLAUDE.md
├── REQUISITOS.md
├── PLANEJAMENTO.md
├── PLANO_DE_IMPLEMENTACAO.md
│
├── docs/
│   ├── ESTRUTURA.md
│   ├── decisions/                 # Decisões técnicas e suas justificativas
│   ├── validation/                # Matriz e resultados revisados da etapa 0
│   └── guides/                    # Guias conforme as funcionalidades existirem
│
├── experiments/                   # Provas técnicas isoladas da etapa 0
│   ├── README.md
│   ├── kde/                       # Captura, aplicação e recuperação no Plasma
│   ├── gui/                       # PySide6, progresso e tarefas demoradas
│   └── packages/                  # pacman/yay e autorização restrita em VM
│
├── src/
│   ├── README.md
│   └── configurador_linux/
│       ├── core/                  # Modelos, contratos, presets e operações
│       ├── services/              # Coordenação dos fluxos de uso
│       ├── adapters/
│       │   ├── distros/           # Particularidades de Arch e CachyOS
│       │   ├── packages/          # Integrações com pacman e yay
│       │   ├── desktop/           # Integrações com KDE Plasma
│       │   └── apps/              # Aplicativos com suporte declarado
│       ├── security/              # Caminhos, exclusões e validação de entradas
│       ├── storage/               # Acesso a presets, backups e histórico
│       ├── gui/                   # Interface gráfica sem regras de instalação
│       ├── cli/                   # Terminal sobre os mesmos serviços da GUI
│       └── resources/             # Recursos da aplicação e esquemas versionados
│
├── tests/
│   ├── README.md
│   ├── unit/                      # Testes isolados com comandos simulados
│   ├── integration/               # Integrações reais somente em VMs descartáveis
│   ├── gui/                       # Fluxos gráficos sem alterações reais no host
│   └── fixtures/                  # Dados sintéticos, mínimos e sem segredos
│
└── packaging/
    ├── README.md
    ├── arch/                      # PKGBUILD e particularidades de empacotamento
    └── integrations/              # Lançador desktop e integração administrativa
```

As subpastas devem ser criadas somente quando receberem conteúdo real e autorizado. Não é necessário antecipar módulos vazios nem usar arquivos de aplicação fictícios para preencher a árvore.

## 3. Limites de responsabilidade

| Pasta | Responsabilidade | Não deve conter |
| --- | --- | --- |
| `docs/` | Explicações, decisões e evidências revisadas | Dumps de configurações, logs sensíveis ou dados pessoais |
| `experiments/` | Provas pequenas e descartáveis para reduzir riscos | Operações automáticas no host ou uma segunda implementação do produto |
| `src/configurador_linux/core/` | Regras de domínio e contratos independentes das interfaces | Widgets, chamadas diretas ao pacman ou gravações de configurações |
| `src/configurador_linux/services/` | Fluxos de captura, prévia, execução e verificação | Detalhes visuais ou comandos arbitrários de manifestos |
| `src/configurador_linux/adapters/` | Integração específica com sistemas e componentes suportados | Promessas de captura universal ou suporte não validado |
| `src/configurador_linux/security/` | Políticas de segurança e validações compartilhadas | Credenciais reais ou garantia de detecção perfeita de segredos |
| `src/configurador_linux/storage/` | Código de persistência e recuperação | Backups, logs e presets reais produzidos pela aplicação |
| `src/configurador_linux/gui/` e `cli/` | Apresentação, seleção e decisões do usuário | Regras de instalação ou manipulação direta de configurações |
| `src/configurador_linux/resources/` | Arquivos distribuídos com a aplicação | Papéis de parede pessoais, temas capturados ou artefatos offline |
| `tests/` | Testes e dados controlados | Cópias da pasta pessoal ou dependência de instalações reais no host |
| `packaging/` | Receitas e arquivos de integração revisados | Binários gerados, pacotes offline ou código privilegiado carregado de uma cópia editável do projeto |

As interfaces chamarão os serviços; os serviços coordenarão o núcleo, os adaptadores e o armazenamento. As validações de segurança devem ser utilizadas nos pontos de entrada e antes das operações sensíveis.

O código de eventual componente privilegiado terá sua localização definida após a prova técnica. Arquivos de instalação em `packaging/` não autorizam executar o projeto como root nem carregar código modificável pelo usuário com privilégios administrativos.

## 4. Separação dos dados de execução

Os seguintes conteúdos não terão pastas de armazenamento neste repositório:

- **Presets do usuário:** repositório próprio, público somente após revisão explícita.
- **Backups e registros:** armazenamento local separado, com permissões e retenção ainda a definir.
- **Pacotes offline e artefatos AUR:** armazenamento separado, sujeito a compatibilidade, confiança e licenças.
- **VMs e snapshots:** armazenamento do ambiente de testes, fora do Git.
- **Credenciais e sessões:** excluídas das capturas e nunca versionadas.

Dados sintéticos em `tests/fixtures/` não substituem um repositório de presets reais. O código em `storage/` gerenciará dados externos; a pasta não será o destino desses dados.

## 5. Crescimento por etapa

| Etapa | Pastas que receberão conteúdo conforme autorização |
| --- | --- |
| 0 — Validação técnica | `experiments/`, `docs/validation/` e `docs/decisions/` |
| 1 — Captura gráfica | Base em `src/`, testes correspondentes e documentação |
| 2 — Aplicação segura | Serviços, adaptadores, segurança, armazenamento e GUI |
| 3 — Programas | Adaptadores de pacotes e distribuição, empacotamento e integrações |
| 4 — Presets avançados | Núcleo de perfis, histórico e `cli/` |
| 5 — Cobertura | Novos adaptadores e testes por componente |
| 6 — Offline | Serviços e armazenamento necessários à preparação e aplicação offline |
| 7 — Outras distribuições | Novos adaptadores e receitas após validação individual |

Nomes de pastas e identificadores de código seguem o padrão em inglês, preservando `configurador_linux` conforme o planejamento. Documentação permanece em português. A organização não define comandos de desenvolvimento nem inicia qualquer etapa de implementação.
