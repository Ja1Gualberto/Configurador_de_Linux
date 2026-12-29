# Plano de implementação por etapas

## Status e referências

- Requisitos: [REQUISITOS.md](REQUISITOS.md).
- Estratégia técnica: [PLANEJAMENTO.md](PLANEJAMENTO.md).
- Orientações de contribuição: [AGENTS.md](AGENTS.md).
- Status: [primeira versão (etapas 0 a 3)](docs/validation/ETAPA_3.md) concluída e [etapa 4 (perfis, histórico Git e terminal)](docs/validation/ETAPA_4.md) implementada, verificada em testes isolados e aceita em VMs Arch e CachyOS com KDE. A [etapa 5](docs/validation/ETAPA_5.md) está em andamento, com um primeiro incremento entregue.

Este documento detalha as etapas 0 a 7 do planejamento em entregas pequenas e verificáveis. Não substitui os requisitos nem consolida tecnologias ainda sujeitas à validação técnica.

**A primeira versão utilizável termina na etapa 3:** interface gráfica, captura e aplicação segura de configurações selecionadas, além de instalação de programas com pacman/yay no Arch e no CachyOS.

## Etapa 0 — Validar a viabilidade técnica

**Objetivo:** resolver os principais riscos antes de consolidar a arquitetura.

### Atividades

1. **Definir a matriz inicial de testes**
   - Arch Linux + KDE Plasma.
   - CachyOS + KDE Plasma.
   - Registrar arquitetura, versões, sessão gráfica e repositórios.
   - Preparar VMs descartáveis com snapshots.

2. **Validar Python e PySide6**
   - Abrir uma interface mínima.
   - Executar tarefas demoradas sem bloquear a janela.
   - Apresentar progresso, erros e solicitações de decisão.

3. **Validar configurações reais do KDE**
   - Experimentar captura e aplicação de cores, ícones, fontes e papel de parede.
   - Identificar ferramentas e APIs adequadas para cada preferência.
   - Verificar necessidade de reiniciar aplicativos ou iniciar outra sessão.

4. **Validar backup e recuperação**
   - Capturar o estado inicial.
   - Fazer backup antes da alteração.
   - Aplicar, verificar e restaurar.
   - Reaplicar para identificar alterações desnecessárias.

5. **Validar instalação autorizada pela GUI**
   - Demonstrar instalação de um pacote de repositório.
   - Testar autorização administrativa restrita com PolicyKit.
   - Investigar a interação entre GUI, yay, revisão do AUR e autenticação.
   - Manter GUI e construção de pacotes como usuário comum.

### Entregas

- Matriz de ambientes testados.
- Resultado das provas técnicas e limitações.
- Stack confirmada ou proposta de ajuste justificada.
- Lista exata de preferências candidatas à primeira versão.

**Condição para avançar:** os fluxos críticos funcionam nas duas distribuições, sem recorrer a execução arbitrária como root.

> Instalações, alterações de configuração e preparação das VMs dependem de autorização específica; não devem ocorrer na máquina principal.

## Etapa 1 — Construir a base e entregar captura gráfica

**Objetivo:** permitir descobrir, selecionar, revisar e exportar configurações sem modificar as preferências da origem.

### 1.1 — Preparar o projeto

Após a etapa 0:

- Criar a estrutura proposta em `src/configurador_linux/`.
- Definir empacotamento Python e versões mínimas.
- Configurar testes do núcleo e da GUI.
- Documentar os comandos reais de desenvolvimento.
- Separar núcleo, serviços, adaptadores, segurança, armazenamento e interfaces.

### 1.2 — Definir os contratos do núcleo

Criar modelos para:

- Ambiente e compatibilidade.
- Capacidades dos adaptadores.
- Itens encontrados e selecionados.
- Preset e recursos associados.
- Avisos e resultados das operações.

Cada adaptador deve declarar separadamente se consegue **detectar, capturar, planejar, aplicar e verificar**.

### 1.3 — Implementar o formato inicial dos presets

- Manifesto JSON com versão de esquema.
- Identificação dos módulos e suas preferências.
- Programas e origens reconhecidas.
- Recursos associados e hashes.
- Referências portáveis à pasta pessoal.
- Validação de dados importados.

Nesta etapa, entregar **presets simples**. Herança e variações ficam para a etapa 4.

### 1.4 — Implementar detecção e inventário

- Distribuição, KDE, usuário e pasta pessoal.
- Ferramentas necessárias disponíveis ou ausentes.
- Pacotes de repositório, externos e de origem desconhecida.
- Origem AUR apenas quando confirmada.

`pacman -Qm` não será tratado como prova de origem no AUR.

### 1.5 — Implementar a captura gráfica

Fluxo:

**Diagnóstico → seleção → revisão → exportação**

Incluir:

- Preferências aprovadas na etapa 0.
- Seleção de programas.
- Exclusão de segredos conhecidos.
- Avisos sobre conteúdo suspeito.
- Revisão de informações identificadoras.
- Validação de caminhos e recursos exportados.

**Condição para concluir:** exportar um preset revisável nas duas distribuições, sem alterar as configurações capturadas e sem alegar cobertura universal.

**Critérios principais:** CA-01, CA-02, CA-03 e CA-07.

## Etapa 2 — Entregar aplicação segura e recuperação

**Objetivo:** transformar o preset em alterações explícitas, autorizadas e verificáveis.

### 2.1 — Implementar o planejamento sem alterações

Ao importar um preset:

1. Validar esquema, recursos e compatibilidade.
2. Resolver os módulos selecionados.
3. Comparar estado atual e desejado.
4. Identificar conflitos e dependências.
5. Apresentar ações e decisões necessárias.

A prévia não pode modificar as configurações do destino.

### 2.2 — Definir conflitos e backups

- Estabelecer políticas por módulo, como perguntar, preservar ou substituir.
- Definir localização, permissões e retenção dos backups.
- Registrar arquivos ausentes antes da aplicação.
- Bloquear substituições quando o backup obrigatório falhar.

### 2.3 — Implementar a execução

- Revalidar o estado antes de alterar.
- Pedir nova decisão quando a situação tiver mudado.
- Adaptar apenas referências conhecidas de usuário e caminhos.
- Preservar preferências não gerenciadas.
- Aplicar somente operações autorizadas.
- Verificar o resultado real.

Registrar estados como: concluído, já conforme, ignorado, bloqueado e falhou.

### 2.4 — Implementar recuperação

- Restaurar arquivos suportados.
- Detectar alterações posteriores à aplicação.
- Solicitar decisão antes de sobrescrevê-las.
- Informar a localização dos backups e os limites da restauração.

### 2.5 — Completar a GUI de aplicação

**Importação → seleção de módulos → prévia → decisões → execução → relatório**

**Condição para concluir:** aplicar com usuário diferente, respeitar módulos não selecionados, reaplicar sem duplicações e restaurar os arquivos suportados.

**Critérios principais:** CA-04, CA-05, CA-06, CA-08 e CA-13.

## Etapa 3 — Integrar pacman/yay e fechar a primeira versão

**Objetivo:** instalar os programas selecionados usando o mesmo fluxo de planejamento, autorização e relatório.

### 3.1 — Pacotes dos repositórios

- Resolver disponibilidade e dependências no destino.
- Distinguir particularidades do Arch e do CachyOS.
- Identificar pacotes já instalados.
- Apresentar atualizações necessárias como ações explícitas.
- Evitar atualizações parciais e transações concorrentes.

### 3.2 — Pacotes do AUR

- Mostrar origem e arquivos executáveis relevantes.
- Solicitar revisão e autorização antes da execução.
- Construir sem root.
- Controlar a elevação apenas nas operações administrativas necessárias.
- Informar ausência do yay e falhas sem contornos silenciosos.

### 3.3 — Integrar programas e configurações

- Aplicar dependências antes das configurações que precisam delas.
- Bloquear ou ignorar operações dependentes quando a instalação falhar.
- Tratar interrupções e cancelamentos nos limites seguros.
- Apresentar resultado por item, inclusive execuções parcialmente concluídas.

### 3.4 — Empacotar e validar a versão

- Preparar PKGBUILD e integrações necessárias.
- Testar instalação da própria aplicação em ambientes limpos.
- Documentar cobertura, requisitos e limitações.

**Condição para concluir:** executar o fluxo completo de captura e aplicação em Arch/KDE e CachyOS/KDE, com pacotes de repositório e AUR.

**Critérios principais:** CA-03, CA-12 e CA-14, além dos critérios anteriores aplicáveis.

### Marco: primeira versão utilizável

Inclui:

- GUI funcional.
- Captura e aplicação da cobertura declarada.
- Presets simples.
- Seleção e instalação de programas.
- Revisão, conflitos, backups, recuperação e relatórios.

Não inclui ainda perfis avançados, terminal completo ou pacote offline.

## Etapa 4 — Presets avançados, histórico e terminal

**Objetivo:** facilitar manutenção e reutilização dos presets.

### Atividades

1. Fechar as regras de precedência: **base → variação → escolhas da execução**.
2. Definir substituição, união e remoção de itens herdados.
3. Rejeitar herança circular.
4. Mostrar o preset efetivo antes da aplicação.
5. Implementar recaptura explícita e revisão das diferenças.
6. Integrar histórico e comparação com Git.
7. Entregar a interface de terminal sobre os mesmos serviços da GUI.

A automação de commits e publicação dos presets dependerá de decisão própria; não será consequência automática da integração com Git.

**Condição para concluir:** resolução determinística dos perfis, atualização revisável e comportamento equivalente entre GUI e terminal.

**Critério principal:** CA-09, com regressão dos critérios anteriores.

## Etapa 5 — Ampliar a cobertura

**Objetivo:** adicionar componentes sem transformar captura ampla em cópia indiscriminada.

Situação: itens 1 a 6 com adaptadores iniciais, com os [limites e pendências registrados](docs/validation/ETAPA_5.md). Mouse, touchpad e padrões de referência embutidos seguem fora.

### Ordem recomendada

1. Preferências do Dolphin e aplicativos padrão.
2. Atalhos, teclado, mouse e touchpad.
3. Painéis, widgets, desktops virtuais e regras de janelas.
4. Energia, notificações e bloqueio.
5. Monitores, áudio e aparência do login.
6. Aplicativos, editores e ferramentas escolhidos a partir do inventário.

Introduzir também referências confiáveis para comparação com padrões, identificadas por ambiente e versão.

### Regra para cada novo adaptador

Só declarar suporte após documentar:

- Preferências capturadas e aplicadas.
- Versões e dependências.
- Conteúdo sensível excluído.
- Portabilidade e limitações.
- Backup e recuperação.
- Testes automatizados e validação real.

**Condição para concluir cada incremento:** o componente passa pelo ciclo capturar → revisar → aplicar → verificar → reaplicar → recuperar.

## Etapa 6 — Entregar o pacote offline completo

**Objetivo:** preparar com internet um conjunto aplicável sem rede em destino compatível.

### Preparação

- Identificar o ambiente e, quando necessário, o inventário do destino.
- Reunir pacotes, dependências, recursos e a própria aplicação.
- Preparar artefatos AUR revisados em ambiente controlado.
- Registrar versões, origens, hashes e assinaturas disponíveis.
- Verificar licenças e completude.
- Manter o artefato separado dos presets públicos.

### Aplicação

- Validar integridade, confiança e compatibilidade.
- Verificar ausências antes da execução.
- Apresentar a transação.
- Aplicar sem downloads ou tentativas online silenciosas.
- Informar itens incompletos sem declarar sucesso.

**Condição para concluir:** passar pelos testes com rede desativada, incluindo artefato incompleto, arquivo adulterado e destino incompatível.

**Critérios principais:** CA-10 e CA-11.

## Etapa 7 — Expandir para outras distribuições

**Objetivo:** adicionar Debian, Ubuntu e Fedora sem presumir equivalência com Arch.

Para cada distribuição:

1. Definir versões e ambiente KDE suportados.
2. Implementar detecção e gerenciamento nativo de pacotes.
3. Definir mapeamentos e alternativas explícitas.
4. Validar privilégios e empacotamento.
5. Repetir os cenários de captura, aplicação e recuperação.
6. Validar separadamente a capacidade offline.

**Condição para concluir:** suporte comprovado e documentado individualmente, não apenas reconhecimento da distribuição.

## Regras de execução para todas as etapas

- Implementar testes junto das funcionalidades, não apenas no final.
- Usar comandos simulados e diretórios temporários nos testes unitários.
- Reservar alterações reais para VMs descartáveis.
- Testar entradas maliciosas, links simbólicos, segredos e falhas parciais.
- Atualizar documentação e cobertura declarada a cada entrega.
- Criar commits pequenos e verificados conforme [AGENTS.md](AGENTS.md).

## Próximo passo recomendado

Fechar as pendências de validação da [etapa 5](docs/validation/ETAPA_5.md): fluxos gráficos dos módulos novos, monitores físicos e os itens ainda não vistos em sessão real.

O registro deste plano não autoriza iniciar a implementação, instalar dependências ou alterar o sistema do usuário.
