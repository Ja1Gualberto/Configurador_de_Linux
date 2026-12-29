# Planejamento de implementação — Configurador de Linux

## 1. Status e referências

- Requisitos de produto: [REQUISITOS.md](REQUISITOS.md).
- Orientações de contribuição e commits: [AGENTS.md](AGENTS.md).
- Detalhamento das etapas e critérios de conclusão: [PLANO_DE_IMPLEMENTACAO.md](PLANO_DE_IMPLEMENTACAO.md).
- Status: primeira versão implementada nas etapas 0 a 3, e etapa 4 (perfis v2, recaptura com diferenças, histórico Git local e terminal) implementada e aceita em VMs Arch e CachyOS com KDE. Ver a [matriz de viabilidade](docs/validation/ETAPA_0.md), a [validação da captura gráfica](docs/validation/ETAPA_1.md), a [validação de aplicação e recuperação](docs/validation/ETAPA_2.md), a [integração de programas](docs/validation/ETAPA_3.md) e a [documentação da etapa 4](docs/validation/ETAPA_4.md).
- Python 3 e PySide6/Qt Widgets foram validados para iniciar a GUI. Os detalhes de arquitetura abaixo descrevem o produto planejado.

## 2. Objetivo e decisões confirmadas

Implementar uma aplicação desktop modular para capturar, revisar, armazenar e reaplicar configurações após a instalação do Linux. O núcleo será compartilhado entre interface gráfica e terminal.

Decisões confirmadas pelo usuário:

- KDE Plasma permanece como ambiente gráfico prioritário.
- Arch Linux e CachyOS terão suporte inicial explícito, com validação independente.
- A primeira versão deve ter interface gráfica e integração com pacman e yay.
- A aplicação não instalará o sistema operacional nem fará backup geral de arquivos pessoais.
- Captura ampla não significa copiar indiscriminadamente todas as configurações nem garantir descoberta de todas as mudanças históricas.
- Versões compatíveis são aceitáveis; diferenças e incompatibilidades devem ser informadas.

Na inspeção realizada durante o planejamento, a máquina de desenvolvimento estava em CachyOS com sessão COSMIC/Wayland, sem as ferramentas KDE necessárias. Isso não altera o foco confirmado no Plasma: seus módulos precisarão ser validados em uma instalação ou VM com KDE. Detectar o ambiente a cada execução, sem fixar essa observação no código.

## 3. Tecnologias propostas

| Componente | Proposta | Justificativa |
| --- | --- | --- |
| Linguagem | Python 3 | Integração com arquivos, processos e ferramentas Linux |
| Interface gráfica | PySide6 + Qt Widgets | Interface desktop sem servidor ou navegador |
| Terminal | argparse, inicialmente | Interface leve sobre os mesmos serviços do núcleo |
| Presets | JSON com esquema versionado | Validação, comparação e evolução do formato |
| Histórico | Git | Versionamento e comparação de capturas |
| Testes | unittest e QtTest na etapa 1 | Aproveita a suíte existente e o PySide6 para exercitar a GUI sem novas dependências |
| Distribuição inicial | Pacote nativo com PKGBUILD | Dependências declaradas e instalação adequada das integrações |

Não começar por aplicação web, Electron ou um grande script Bash. O domínio exige operações locais testáveis, controle de privilégios e tratamento cuidadoso de arquivos.

Definir versões mínimas das dependências, ferramenta de empacotamento Python e comandos reais de desenvolvimento durante a preparação da base. Não presumir que ferramentas planejadas já estejam instaladas ou configuradas.

## 4. Arquitetura

```text
Interface gráfica       Terminal
        └────────┬─────────┘
                 ↓
       Serviços da aplicação
       ├─ Inventário e captura
       ├─ Presets e comparação
       ├─ Planejamento das alterações
       ├─ Aplicação e verificação
       └─ Backups e recuperação
                 ↓
       Adaptadores especializados
       ├─ Arch / CachyOS
       ├─ pacman / yay
       ├─ KDE Plasma
       └─ Aplicativos suportados
```

A interface não executará alterações diretamente. Os serviços produzirão operações estruturadas e invocarão adaptadores especializados. A mesma operação deverá ter o mesmo significado no terminal e na interface gráfica.

Estrutura de evolução sugerida. Na etapa 1, cada responsabilidade implementada ocupa um módulo em `src/configurador_linux/`, conforme o [guia de desenvolvimento](src/README.md). A árvore abaixo inclui expansões futuras.

```text
src/configurador_linux/
├── core/           # Presets, operações e compatibilidade
├── services/       # Captura, planejamento e aplicação
├── adapters/
│   ├── distros/    # Particularidades de cada distribuição
│   ├── packages/   # pacman, yay e futuros gerenciadores
│   ├── desktop/    # KDE Plasma
│   └── apps/       # Configurações por aplicativo
├── security/       # Exclusões, caminhos e validações
├── storage/        # Backups, histórico e registros
├── gui/
└── cli/

tests/
packaging/
```

## 5. Descoberta e captura

### 5.1. Classificação dos itens

Não copiar automaticamente toda a pasta `~/.config`: ela pode conter credenciais, caches, histórico e informações específicas da máquina.

| Classificação | Tratamento |
| --- | --- |
| Componente suportado | Capturar preferências conhecidas de maneira estruturada |
| Arquivo identificado, mas não suportado | Apresentar como candidato e exigir revisão explícita |
| Conteúdo sensível ou fora do escopo | Excluir e informar |
| Item desconhecido | Registrar a limitação sem alegar cobertura |

Um candidato não suportado não terá aplicação automática prometida. Captura e reaplicação devem declarar separadamente suas capacidades.

Cada adaptador deverá definir como detectar, capturar, comparar, planejar, aplicar e verificar seu componente. As capacidades e versões suportadas precisam ser consultáveis pela aplicação.

### 5.2. KDE Plasma

Preferir ferramentas e interfaces próprias do KDE para configurações conhecidas, quando disponíveis e validadas. Não tratar todos os seus formatos como INI genérico.

Ordem sugerida de expansão:

1. Cores, ícones, fontes e papel de parede.
2. Preferências do Dolphin e aplicativos padrão.
3. Atalhos, teclado, mouse e touchpad.
4. Painéis, widgets, desktops virtuais e regras de janelas.
5. Energia, notificações e bloqueio.
6. Monitores, áudio e aparência do login.

Os grupos mais dependentes de hardware, sessão ou privilégios exigirão validação adicional. Informar quando uma alteração depender de reiniciar um aplicativo ou iniciar nova sessão; não encerrar a sessão automaticamente.

A lista exata de preferências suportadas na primeira versão será delimitada após a prova técnica.

### 5.3. Comparação com padrões

Começar pela captura do estado atual. Introduzir posteriormente referências de instalações limpas compatíveis, identificadas por distribuição, versão e componentes relevantes.

Distinguir nos relatórios:

- Diferença confirmada em relação à referência.
- Configuração capturada sem referência disponível.

Não classificar automaticamente toda configuração encontrada como alteração feita pelo usuário. A falta de referência não impede a captura.

## 6. Modelo dos presets e perfis

O formato deverá registrar:

- Versão do esquema e compatibilidade declarada.
- Módulos e preferências selecionados.
- Programas, versões observadas e suas origens reconhecidas.
- Recursos necessários, como imagens, temas e fontes.
- Referências portáveis ao usuário e aos caminhos de destino.
- Informações de integridade dos recursos.

Backups, logs, credenciais e pacotes binários não entrarão automaticamente no repositório de presets.

Proposta de precedência:

```text
Base → variação selecionada → escolhas da execução
```

A variação substituirá apenas valores explicitamente definidos. Listas terão regras próprias por tipo de dado, evitando duplicações. Rejeitar heranças circulares. As regras detalhadas e a política para remoção de itens herdados deverão ser fechadas e testadas antes de entregar os perfis.

Adaptar referências conhecidas à pasta pessoal do destino. Não fazer substituição textual indiscriminada em arquivos arbitrários ou binários.

## 7. Aplicação, conflitos e recuperação

### 7.1. Planejamento sem alterações

Antes de executar:

1. Validar preset, integridade, módulos e compatibilidade.
2. Identificar diferenças e conflitos com o destino.
3. Listar programas, dependências e ações administrativas.
4. Mostrar itens não suportados ou incompatíveis.
5. Solicitar as decisões e autorizações necessárias.

### 7.2. Execução

1. Verificar novamente o estado dos itens antes de alterá-los.
2. Solicitar nova decisão se houver mudança relevante desde a revisão.
3. Criar os backups previstos antes de substituir arquivos.
4. Executar as ações autorizadas na ordem das dependências.
5. Verificar o resultado e registrar sucessos, falhas e itens ignorados.

Manter registros por execução e estados por operação. Evitar concorrência entre transações de pacotes. Cancelamentos e interrupções precisam respeitar os limites seguros de cada operação; não prometer cancelamento instantâneo de uma instalação em andamento.

### 7.3. Reaplicação e recuperação

Comparar o estado desejado com o atual para evitar duplicações e mudanças desnecessárias. Operações não reaplicáveis com segurança deverão pedir decisão.

Oferecer restauração dos arquivos suportados, verificando antes se houve alterações posteriores. Informar a localização e as limitações dos backups.

Backup de configurações não equivale a desfazer instalações, scripts de pacotes ou todos os efeitos da execução. Não remover automaticamente programas ou dependências como suposto rollback geral.

## 8. Programas e privilégios

### 8.1. Inventário

Detectar e permitir selecionar:

- Pacotes dos repositórios configurados.
- Pacotes externos aos repositórios.
- Pacotes cuja origem no AUR foi confirmada.
- Pacotes de origem desconhecida.

`pacman -Qm` identifica pacotes externos aos repositórios conhecidos, não prova que vieram do AUR.

No CachyOS, registrar repositórios e particularidades relevantes, inclusive requisitos de arquitetura quando aplicável. Não substituir silenciosamente pacotes específicos do CachyOS por pacotes do Arch nem presumir intercambialidade dos artefatos.

### 8.2. Execução e autorização

- Executar a interface e o núcleo como usuário comum.
- Usar uma integração administrativa restrita, com PolicyKit, para operações aprovadas que exijam privilégios.
- Validar a integração em prova técnica; o componente privilegiado não poderá executar comandos arbitrários enviados pelo preset.
- Não executar código administrativo a partir de arquivos do projeto modificáveis pelo usuário como se fossem um componente privilegiado instalado e confiável.
- Não construir pacotes AUR como root.
- Mostrar PKGBUILDs e outros arquivos executáveis relevantes antes da autorização.
- Não capturar, registrar ou armazenar senhas de autenticação.
- Validar a interação entre GUI, yay, revisão de código e elevação antes de fechar o mecanismo definitivo.
- Informar explicitamente qualquer preparação necessária se yay ou outra dependência estiver ausente.

Não provocar atualizações parciais do Arch. Atualizações necessárias devem aparecer como ações explícitas e autorizadas, nunca acontecer escondidas. Não contornar falhas com opções perigosas de substituição forçada ou ignorando dependências.

## 9. Segurança e armazenamento

Tratar qualquer preset importado como entrada não confiável, inclusive presets obtidos por Git.

Proteções previstas:

- Não permitir scripts arbitrários no manifesto.
- Validar caminhos e restringir destinos de escrita às áreas autorizadas.
- Bloquear travessia de diretórios e extração insegura de arquivos compactados.
- Tratar links simbólicos para impedir escrita fora dos destinos permitidos.
- Excluir segredos conhecidos e sinalizar conteúdo suspeito para revisão.
- Manter logs sem segredos e sem despejo indiscriminado de configurações.
- Tratar temas e widgets que contenham código como conteúdo ativo sujeito à revisão de confiança.

Separar os armazenamentos:

| Conteúdo | Política |
| --- | --- |
| Código da aplicação | Repositório privado já criado; não alterar sua visibilidade automaticamente |
| Presets | Repositório escolhido pelo usuário, podendo ser público após revisão |
| Pacote offline | Artefato separado, sujeito a tamanho, compatibilidade e licenças |
| Backups e registros | Armazenamento local separado dos presets públicos |

A análise automática de segredos não substitui revisão humana antes de publicação. Remover um segredo em um commit posterior não apaga o histórico público anterior.

## 10. Funcionamento offline

### 10.1. Preparação com internet

1. Definir a distribuição, arquitetura e estado de destino compatíveis; obter um inventário do destino quando necessário.
2. Resolver os programas selecionados e suas dependências.
3. Preparar os pacotes AUR revisados em ambiente controlado, sem root para construção.
4. Incluir configurações, recursos e os componentes necessários para executar a própria ferramenta no destino.
5. Registrar versões, origens, assinaturas disponíveis e hashes.
6. Validar completude e restrições de redistribuição dos artefatos.

### 10.2. Aplicação sem internet

1. Validar integridade, confiança e compatibilidade do conjunto.
2. Verificar se os pacotes e dependências necessários estão presentes.
3. Apresentar a transação proposta.
4. Aplicar sem downloads e sem tentativas online silenciosas.
5. Informar ausências ou incompatibilidades e não declarar sucesso para itens incompletos.

Um pacote preparado para um estado do Arch ou CachyOS não é universal. Pode ser necessário regenerá-lo se o destino estiver diferente. Hashes verificam integridade, mas não estabelecem por si só a confiança na origem.

## 11. Interface prevista

Fluxos principais da GUI:

1. Diagnóstico do ambiente e limitações encontradas.
2. Captura com seleção de módulos e programas.
3. Revisão de configurações, exclusões e possíveis dados sensíveis.
4. Criação ou atualização do preset.
5. Importação e seleção do preset e do perfil.
6. Prévia de aplicação, conflitos e autorizações.
7. Progresso e relatório dos resultados.
8. Consulta de execuções e recuperação de arquivos suportados.

Histórico, comparação avançada, perfis e exportação offline aparecerão conforme suas etapas forem entregues, sem apresentar telas fictícias como funcionalidades prontas. Operações demoradas não devem bloquear a interface.

## 12. Etapas de implementação

| Etapa | Entrega | Condição para avançar |
| --- | --- | --- |
| 0 — Validação técnica | Ambiente de testes Arch/CachyOS com KDE; validar preferências KDE e autenticação de pacotes | Fluxos críticos demonstrados em VM |
| 1 — Captura gráfica | GUI, detecção do ambiente, inventário e captura limitada de preferências | Exportação revisável sem alterar as configurações da origem |
| 2 — Aplicação segura | Prévia, conflitos, backups, aplicação e restauração de arquivos | Reaplicação sem duplicação e recuperação testada |
| 3 — Programas | Instalação por pacman/yay, confirmação do AUR e relatório integrado | Fluxo completo validado em instalações limpas |
| 4 — Presets avançados | Base e variações, atualização, histórico, comparação e terminal | Regras determinísticas e equivalência entre interfaces |
| 5 — Ampliar cobertura | Mais módulos KDE, editores e aplicativos; referências de padrões | Suporte documentado por componente |
| 6 — Offline completo | Preparação e aplicação de pacote transportável | Teste aprovado com rede desativada |
| 7 — Outras distribuições | Debian, Ubuntu e Fedora | Validação própria por distribuição |

Dependência principal: concluir a validação técnica antes de consolidar o núcleo e a integração administrativa. A aplicação segura precede a instalação integrada de programas; a preparação offline depende de ambas.

A primeira versão utilizável termina na etapa 3, com interface gráfica, Arch/CachyOS, pacman/yay e cobertura inicial declarada de configurações. Segurança, revisão e backup fazem parte dessa entrega, não de uma fase opcional posterior.

As etapas seguintes continuam sendo capacidades desejadas, mas não são prometidas como prontas na primeira versão.

## 13. Testes e critérios de conclusão

### 13.1. Testes automatizados

Implementar os testes junto do núcleo, cobrindo:

- Validação, rejeição de formatos inválidos e evolução de esquemas.
- Herança, resolução de perfis e comparação de configurações.
- Exclusão de segredos e ausência de dados sensíveis nos registros.
- Adaptação segura de usuário e caminhos.
- Bloqueio de caminhos maliciosos, links simbólicos e arquivos compactados inseguros.
- Conflitos, backups e restauração com mudanças posteriores.
- Reaplicação sem duplicações ou alterações desnecessárias.
- Falhas, interrupções e estados parciais.
- Contratos dos adaptadores e tratamento de saídas dos processos externos.
- Fluxos da GUI sem executar mudanças reais na máquina de desenvolvimento.

Testes unitários deverão simular os comandos externos e usar diretórios temporários. Os testes de integração com alteração real ocorrerão em VMs descartáveis com snapshots e usuários de teste.

### 13.2. Matriz inicial

Validar Arch Linux + KDE e CachyOS + KDE separadamente. Escolher e registrar versões, arquitetura, sessão gráfica e repositórios testados na etapa 0. A sessão COSMIC da máquina de desenvolvimento não valida os módulos do KDE nem passa a ser um desktop suportado.

### 13.3. Cenário principal de aceitação

1. Configurar uma máquina KDE de origem dentro da cobertura declarada.
2. Capturar e revisar o preset.
3. Aplicar em outra instalação compatível com usuário e pasta pessoal diferentes.
4. Conferir o estado real dos itens aplicados.
5. Reaplicar sem duplicações.
6. Restaurar os arquivos suportados e verificar o resultado.

Para o modo offline, repetir o cenário com a rede desativada e incluir testes de dependências ausentes e destino incompatível.

Usar os critérios CA-01 a CA-14 de REQUISITOS.md conforme as respectivas capacidades forem entregues. Registrar limitações reais e resultados das verificações; testes simulados não equivalem à validação em uma sessão KDE real.

## 14. Riscos e decisões ainda abertas

- Integração exata entre GUI, yay e autorização administrativa.
- Versões e arquiteturas inicialmente suportadas, com particularidades do CachyOS.
- Cobertura mínima de preferências e aplicativos na primeira versão.
- APIs e ferramentas KDE utilizáveis em cada versão, especialmente painéis e widgets.
- Formato detalhado dos esquemas, migrações e regras das listas herdadas.
- Retenção e localização dos backups e política de recuperação após falha parcial.
- Política de commits e publicação dos presets dentro da futura aplicação, distinta dos commits de desenvolvimento.
- Composição e compatibilidade de artefatos offline em distribuições rolling release.
- Licenças e confiança de temas, fontes, widgets e pacotes redistribuídos.

Fechar essas decisões na etapa correspondente, com evidência técnica e atualização da documentação. Não implementar opções inseguras apenas para aparentar cobertura completa.

## 15. Primeiro passo de execução

Iniciar pela etapa 0 e demonstrar, em ambiente descartável:

1. Captura e reaplicação de algumas preferências reais do KDE.
2. Instalação autorizada de um pacote a partir da GUI.
3. Backup, reaplicação e restauração de configurações.

Somente depois ampliar a interface, a cobertura de aplicativos e os fluxos offline. Salvar este planejamento não autoriza iniciar essas operações na máquina principal.

## 16. Referências técnicas

- [Qt for Python / PySide6](https://doc.qt.io/qtforpython-6/).
- [ArchWiki — atualizações parciais não são suportadas](https://wiki.archlinux.org/title/System_maintenance#Partial_upgrades_are_unsupported).

Consultar a documentação correspondente às versões efetivamente utilizadas durante a implementação.
