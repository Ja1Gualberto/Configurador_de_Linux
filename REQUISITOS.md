# Requisitos — Configurador de Linux

Status: levantamento inicial validado por respostas do usuário. A [primeira versão](docs/validation/ETAPA_3.md) inclui captura, aplicação e recuperação de preferências e instalação de programas; a [etapa 4](docs/validation/ETAPA_4.md) acrescenta perfis v2 com herança, recaptura revisável, histórico Git local e interface de terminal dentro da cobertura documentada. Uso offline e outras distribuições seguem pendentes.

Este documento consolida 21 perguntas iniciais e 6 perguntas complementares respondidas interativamente no terminal. Distingue decisões confirmadas, limites técnicos e pontos ainda pendentes. Não define linguagem, framework ou arquitetura definitiva.

Complemento confirmado durante o planejamento: manter KDE Plasma como foco e incluir explicitamente Arch Linux e CachyOS no suporte inicial. A estratégia técnica proposta está em [PLANEJAMENTO.md](PLANEJAMENTO.md).

## 1. Objetivo

Criar uma ferramenta pessoal para capturar configurações de uma instalação Linux, organizá-las em presets e reaplicá-las após uma nova instalação, inclusive em outra máquina com hardware semelhante.

O objetivo é reproduzir programas, aparência e preferências de uso, não clonar integralmente o sistema ou realizar backup de arquivos pessoais.

“Reproduzir as configurações” significa buscar um ambiente funcionalmente equivalente, aceitando versões compatíveis de programas e avisando sobre incompatibilidades. Não há exigência de versões idênticas nem garantia de equivalência absoluta entre máquinas.

## 2. Decisões confirmadas

| Tema | Decisão |
| --- | --- |
| Distribuição prioritária | Arch Linux |
| Distribuições do suporte inicial | Arch Linux e CachyOS, com validação específica de cada uma |
| Distribuições futuras | Debian, Ubuntu e Fedora |
| Ambiente gráfico | KDE Plasma |
| Momento de execução | Pós-instalação, em um Linux já instalado |
| Máquinas de destino | Hardware semelhante ao da origem |
| Gerenciadores iniciais | pacman e yay |
| Captura | Estado atual, combinado com comparação com padrões quando houver referência confiável |
| Presets | Base compartilhada e variações por perfil |
| Aplicação | Completa ou por módulos |
| Interfaces desejadas | Terminal e interface gráfica |
| Prioridade de interface na primeira versão | Interface gráfica |
| Armazenamento dos presets | Git público, com proteção de informações sensíveis |
| Uso offline | Pacote completo preparado previamente com internet |
| Atualização dos presets | Por comando explícito, sem monitoramento contínuo solicitado |
| Histórico | Versões e comparação entre capturas |
| Conflitos | Política por módulo, com perguntas e backup antes de sobrescrever |
| Credenciais e segredos | Excluir e avisar; revisar antes de publicar |
| Usuário de destino | Pode ter nome e caminho de pasta pessoal diferentes |

## 3. Escopo das configurações

### 3.1. KDE Plasma — aparência

- Tema global, cores, decoração de janelas, ícones, cursores e fontes.
- Painéis, lançadores, widgets e disposição da área de trabalho.
- Papéis de parede e recursos necessários à sua aplicação.
- Tela de login e tela de bloqueio, quando compatíveis.
- Efeitos, regras de janelas e desktops virtuais.

### 3.2. KDE Plasma — comportamento

- Atalhos globais e layout de teclado.
- Preferências de mouse e touchpad.
- Energia, suspensão, desligamento da tela e comportamento da tampa.
- Idioma, fuso horário, notificações e aplicativos padrão.
- Monitores, resolução, escala, disposição de telas e preferências de áudio, respeitando o hardware disponível.
- Preferências do Dolphin, associações de arquivos e comportamento de navegação.

### 3.3. Aplicativos e desenvolvimento

- Detectar configurações do maior número possível de aplicativos instalados, sem prometer cobertura universal.
- Incluir editores, suas extensões e preferências.
- Incluir ferramentas de desenvolvimento, como linguagens, gerenciadores de versões e ferramentas de compilação, conforme forem identificadas e selecionadas.
- Inventariar programas e permitir escolher quais entram no preset.
- A lista concreta de aplicativos, editores, extensões e ferramentas ainda será definida a partir do inventário e da seleção do usuário.

### 3.4. Recursos auxiliares

Incluir arquivos necessários para materializar as configurações selecionadas, como imagens de papel de parede, fontes e recursos de temas. Essa inclusão não autoriza capturar documentos, fotos e outros arquivos pessoais indiscriminadamente.

## 4. Requisitos funcionais

### RF-01 — Identificar o ambiente

Detectar distribuição, versões relevantes, ambiente KDE Plasma, usuário, caminho da pasta pessoal e informações de hardware necessárias para avaliar compatibilidade. Registrar esses dados no contexto da captura, com revisão dos dados que possam identificar a máquina antes de publicação.

### RF-02 — Descobrir e capturar configurações

Descobrir configurações atuais dentro do escopo, apresentar os itens encontrados e permitir selecionar ou excluir itens. Informar componentes não reconhecidos ou não suportados, em vez de alegar captura completa.

### RF-03 — Comparar com padrões

Comparar as configurações com padrões ou uma instalação de referência quando existir uma referência confiável e compatível. Distinguir diferenças confirmadas de configurações apenas capturadas. A ausência de referência não deve impedir capturar o estado atual.

### RF-04 — Inventariar e selecionar programas

Detectar programas instalados, identificar sua origem quando possível e permitir seleção antes de incluí-los. No Arch e no CachyOS, contemplar pacotes dos repositórios configurados gerenciados por pacman e pacotes do AUR gerenciados com yay. Distinguir pacotes e repositórios específicos de cada distribuição, sem presumir equivalência. O tratamento de dependências deve acompanhar a instalação e a preparação offline.

### RF-05 — Organizar base e variações

Permitir uma configuração-base compartilhada e perfis com variações. Antes de aplicar, apresentar o conjunto efetivo de configurações. As regras de precedência entre base e variações ainda precisam ser definidas.

### RF-06 — Aplicar presets

Permitir aplicação completa ou seleção de módulos, incluindo programas, aparência, comportamento e configurações de aplicativos. Mostrar os itens selecionados e avisos de compatibilidade antes de executar alterações.

### RF-07 — Tratar conflitos e fazer backup

Permitir políticas por módulo e solicitar decisão quando houver conflito conforme a política escolhida. Criar backup dos arquivos que serão substituídos antes da alteração e informar sua localização. A extensão de uma restauração automatizada ainda precisa ser definida; backup de arquivos não equivale a desfazer instalações de pacotes ou todas as ações executadas.

### RF-08 — Reaplicar sem duplicações

Evitar duplicação de entradas, alterações desnecessárias e reinstalação sem necessidade. Identificar o que já está conforme o preset. Quando uma operação não puder ser reaplicada com segurança, avisar e pedir decisão.

### RF-09 — Atualizar sob solicitação

Permitir nova captura por comando explícito, identificar mudanças em relação ao preset anterior e apresentar as diferenças para revisão antes da atualização. Não foi solicitado um serviço de monitoramento contínuo.

### RF-10 — Manter histórico e comparação

Permitir consultar versões e comparar capturas de presets. Utilizar armazenamento compatível com versionamento em Git; a automação de commits, envio ao repositório e autenticação ainda será definida.

### RF-11 — Preparar pacote offline

Com internet disponível na etapa de preparação, reunir preset, configurações, recursos, pacotes selecionados e dependências necessários para aplicação em um destino compatível. Para o AUR, preparar os artefatos e dependências de construção ou instalação necessários à estratégia adotada, sem presumir que uma lista de pacotes seja suficiente.

### RF-12 — Validar e aplicar offline

Validar a completude do pacote e a compatibilidade do destino. Permitir aplicar o conteúdo preparado sem rede. Informar exatamente os itens ausentes ou incompatíveis e não apresentar como concluída uma instalação incompleta. O processo de preparação e aplicação não deve executar ações online silenciosamente para contornar ausências.

### RF-13 — Proteger dados sensíveis

Excluir segredos conhecidos, como senhas, tokens, chaves privadas, cookies e sessões autenticadas. Sinalizar conteúdo suspeito e solicitar revisão antes de disponibilizar presets para publicação. A detecção automática não deve ser apresentada como garantia de ausência de segredos.

### RF-14 — Adaptar usuário e caminhos

Permitir aplicação com outro nome de usuário e outra pasta pessoal. Adaptar referências conhecidas ao usuário e aos caminhos de destino. Sinalizar referências ambíguas ou não conversíveis com segurança, sem substituições indiscriminadas em arquivos binários ou texto arbitrário.

### RF-15 — Revisar ações do AUR

Apresentar origem dos pacotes e ações propostas. Solicitar autorização antes de construir ou executar código de preparação e instalação do AUR. Informar falhas; a seleção de um pacote não representa confiança irrestrita em seu conteúdo.

### RF-16 — Oferecer interface gráfica e terminal

Disponibilizar as duas formas de uso ao longo do projeto. A interface gráfica faz parte das prioridades da primeira versão. O formato da interface de terminal — comandos, menus ou ambos — e sua etapa de entrega permanecem pendentes.

### RF-17 — Avisar incompatibilidades

Registrar versões relevantes e aceitar versões compatíveis, sem exigir igualdade exata. Avisar sobre diferenças de versão, hardware, recursos ausentes ou formatos de configuração que possam afetar o resultado. Não aplicar silenciosamente um ajuste reconhecidamente incompatível.

## 5. Requisitos não funcionais e restrições

- **Segurança:** não publicar segredos conhecidos; revisão humana permanece necessária, principalmente em configurações de aplicativos.
- **Previsibilidade:** apresentar ações, conflitos e avisos antes das alterações que dependam de aprovação.
- **Preservação:** não sobrescrever arquivos de configuração sujeitos a substituição sem o backup previsto.
- **Rastreabilidade:** informar o que foi capturado, aplicado, ignorado ou falhou, evitando incluir segredos nos registros.
- **Compatibilidade:** validar resultados por distribuição, versão do KDE e características relevantes do destino; suporte futuro não significa suporte já entregue.
- **Portabilidade:** separar dados da máquina de origem das preferências reutilizáveis sempre que tecnicamente seguro.
- **Uso offline:** depender de preparação prévia e compatibilidade do pacote, não de downloads durante a aplicação offline.
- **Permissões:** solicitar privilégios somente quando necessários a ações aprovadas. Instalação de pacotes e certos ajustes de sistema podem exigir autorização administrativa.

## 6. Fora do escopo confirmado

- Instalar o próprio Linux, particionar ou formatar discos.
- Clonar integralmente a máquina ou produzir uma imagem completa do sistema.
- Fazer backup geral de documentos, fotos, vídeos, downloads ou de toda a pasta pessoal.
- Capturar e reaplicar ajustes avançados de serviços, inicialização, rede, firewall, VPN, discos, fstab, grupos, permissões, drivers, módulos e parâmetros de kernel.
- Incluir credenciais e sessões autenticadas nos presets públicos.
- Garantir captura de todas as mudanças feitas desde a instalação sem uma referência anterior confiável.
- Garantir resultado idêntico em qualquer hardware, distribuição ou versão de aplicativo.
- Exigir versões exatas de todos os programas.

**Observação sobre ajustes de sistema:** a seleção de aparência da tela de login e de preferências como fuso horário permanece no escopo solicitado, embora possa exigir privilégios. Isso não autoriza ampliar o projeto para administração geral do sistema; os limites desses módulos precisam ser detalhados.

**Itens não confirmados:** personalização de shell e terminal, aliases, configurações de Git/SSH, dados específicos de navegadores e outras integrações não selecionadas não são requisitos fechados. A captura ampla de aplicativos não autoriza copiar automaticamente todos esses dados.

## 7. Prioridades de entrega

### Primeira versão — prioridades expressamente escolhidas

1. Capturar e aplicar configurações no Arch Linux e no CachyOS com KDE Plasma.
2. Detectar e instalar programas utilizando pacman e yay, com seleção do usuário.
3. Disponibilizar interface gráfica.

Essas prioridades não dispensam os cuidados de segurança, revisão e backup necessários às funcionalidades entregues. A cobertura inicial de configurações e aplicativos deverá ser delimitada antes de prometer uma primeira versão completa.

### Capacidades confirmadas cuja etapa de entrega ainda será definida

- Pacote completo para uso offline.
- Interface de terminal.
- Preset-base e variações.
- Histórico, comparação e atualização de presets.
- Expansão da cobertura de aplicativos e preferências.

### Expansão futura explicitamente desejada

Suporte a Debian, Ubuntu e Fedora, com gerenciadores nativos e mapeamento de pacotes próprios. pacman e yay são a escolha inicial para Arch, não uma solução universal para essas distribuições.

## 8. Fluxo de uso esperado

1. Abrir a ferramenta na máquina de origem e identificar o ambiente.
2. Detectar configurações e programas dentro do escopo.
3. Comparar com padrões quando houver referência confiável.
4. Selecionar programas e configurações; revisar exclusões, avisos e possíveis dados sensíveis.
5. Criar ou atualizar a base e suas variações.
6. Revisar diferenças e armazenar os presets com histórico em Git público, sem segredos.
7. Quando necessário, preparar com internet o pacote completo para aplicação offline.
8. Na máquina de destino, validar compatibilidade e escolher aplicação completa ou por módulos.
9. Revisar conflitos e ações do AUR, realizar backups e aplicar as escolhas autorizadas.
10. Apresentar resultados, itens ignorados, falhas e localização dos backups.

## 9. Critérios iniciais de aceitação

| ID | Cenário | Resultado esperado |
| --- | --- | --- |
| CA-01 | Capturar configurações suportadas no Arch e no CachyOS com KDE | Os itens são identificados, apresentados para seleção e registrados no preset, com validação em cada distribuição. |
| CA-02 | Não existir referência dos padrões | A captura continua, mas não afirma identificar todas as alterações pós-instalação. |
| CA-03 | Detectar programas oficiais e do AUR | O usuário seleciona os programas e visualiza a origem reconhecida. |
| CA-04 | Aplicar apenas um módulo | Módulos não selecionados não têm suas configurações alteradas; dependências necessárias são informadas. |
| CA-05 | Encontrar configuração existente em conflito | A política do módulo é respeitada, a decisão necessária é solicitada e há backup antes da substituição. |
| CA-06 | Reaplicar o mesmo preset | Não há duplicações ou mudanças desnecessárias nos itens suportados. |
| CA-07 | Encontrar segredo conhecido ou arquivo suspeito | O segredo conhecido é excluído e o usuário recebe aviso para revisão. |
| CA-08 | Aplicar com outro usuário | Caminhos suportados são adaptados; referências não seguras são sinalizadas. |
| CA-09 | Atualizar um preset após mudanças locais | As diferenças são apresentadas antes de confirmar a nova versão. |
| CA-10 | Aplicar pacote offline completo em destino compatível | Os itens preparados são aplicados sem acesso à internet. |
| CA-11 | Faltar pacote ou dependência no modo offline | A ausência é informada e o item não aparece como instalado com sucesso. |
| CA-12 | Preparar ou instalar pacote AUR | Origem e ações são apresentadas e a execução depende da confirmação prevista. |
| CA-13 | Encontrar versão ou hardware incompatível | Há aviso e tratamento explícito, sem promessa de equivalência exata. |
| CA-14 | Usar a primeira versão | A interface gráfica permite o fluxo de captura e aplicação dentro da cobertura declarada. |

Os critérios se aplicam às capacidades quando entregues; não significam que todas foram escolhidas para a primeira versão.

## 10. Limites técnicos e riscos

- **Histórico desconhecido:** sem estado anterior ou referência confiável, não é possível reconstruir com certeza tudo o que foi alterado após a instalação.
- **Cobertura de aplicativos:** arquivos, formatos e locais variam; a ferramenta deve declarar suporte e limitações por componente.
- **Arch e atualizações:** atualizações podem mudar dependências, ABI e formatos de configuração. Um pacote offline pode não ser adequado a uma instalação de destino em outro estado.
- **AUR:** fontes, dependências e scripts podem mudar ou desaparecer. Preparação offline exige artefatos completos e revisão de código executado.
- **Hardware:** identificação de monitores e dispositivos pode mudar mesmo entre máquinas semelhantes; ajustes precisam de validação e, eventualmente, decisão manual.
- **KDE:** algumas preferências podem exigir reinício de aplicativo, nova sessão ou tratamento específico da versão.
- **Publicação:** remover um segredo depois de enviá-lo ao Git não o elimina automaticamente do histórico público. Revisão deve ocorrer antes da publicação.
- **Distribuição offline:** tamanho dos artefatos e licenças de programas, fontes e temas podem limitar o que pode ser redistribuído publicamente.
- **Restauração:** backups de configurações não tornam instalação e execução de código transacionais nem garantem desfazer todos os efeitos.

## 11. Pendências para o planejamento técnico

1. Versões e arquiteturas iniciais de Arch Linux, CachyOS e KDE Plasma, e ambiente de teste representativo.
2. Lista mínima de configurações e aplicativos oficialmente suportados na primeira versão.
3. Linguagem, framework gráfico, formato dos presets e organização do projeto.
4. Formato e momento de entrega da interface de terminal.
5. Regras de precedência e resolução de conflitos entre base e variações.
6. Fonte, manutenção e validade das referências usadas na comparação com padrões.
7. Limites da captura de navegadores, editores e ferramentas de desenvolvimento, distinguindo preferências de dados pessoais.
8. Detalhamento dos ajustes de login, fuso horário e outros itens que exijam privilégios, sem ampliar o escopo de administração do sistema.
9. Regras concretas de exclusão de segredos e identificadores pessoais, com revisão antes da publicação.
10. Automação ou não de commits e publicação em Git; escolha do provedor do repositório.
11. Formato, tamanho esperado, compatibilidade, integridade e local de armazenamento do pacote offline; não está decidido publicar binários junto aos presets no Git público.
12. Estratégia de dependências e construção do AUR para destinos offline compatíveis.
13. Local, retenção e extensão da restauração de backups; política para falha parcial.
14. Tratamento de recursos ausentes e de ações que exijam encerrar a sessão ou reiniciar aplicativos.
15. Critérios e cronograma de expansão para Debian, Ubuntu e Fedora.

## 12. Avaliação de viabilidade

O projeto é viável com implementação incremental, cobertura declarada por componente e validação em ambientes compatíveis. Captura ampla, preparação offline, portabilidade entre distribuições e uma interface gráfica tornam o projeto maior que um simples script de pós-instalação.

Não é viável prometer descoberta perfeita de todas as alterações históricas nem reprodução absolutamente idêntica em qualquer sistema. A proposta viável é capturar o estado reconhecido, permitir seleção e revisão, reaplicar com segurança e comunicar explicitamente limitações e incompatibilidades.
