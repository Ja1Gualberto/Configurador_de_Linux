# Orientações para agentes e contribuidores

## Contexto e fontes de referência

Este projeto é um configurador Linux de pós-instalação baseado em presets. Leia [REQUISITOS.md](REQUISITOS.md) antes de alterar comportamento e [PLANEJAMENTO.md](PLANEJAMENTO.md) antes de implementar arquitetura ou iniciar uma etapa.

- Requisitos descrevem o que foi solicitado; o planejamento descreve a estratégia proposta.
- Captura, aplicação, recuperação e instalação de programas estão em `src/configurador_linux/`, nos limites documentados. Não apresentar perfis, uso offline ou suporte a outras distribuições como existentes.
- Manter KDE Plasma como foco e validar Arch Linux e CachyOS separadamente.
- Debian, Ubuntu e Fedora são expansões futuras. COSMIC não faz parte do suporte confirmado, mesmo que seja a sessão da máquina de desenvolvimento.
- A primeira versão deve priorizar GUI, captura/aplicação com segurança e programas por pacman/yay.
- Responder e escrever documentação em português. Usar identificadores de código em inglês, seguindo o padrão do código quando existir.

## Limites de atuação

- Trabalhar somente no escopo autorizado. Um pedido de documentação não autoriza iniciar a implementação ou alterar o Linux do usuário.
- Não ampliar o projeto para instalação do sistema, particionamento, clonagem ou backup geral de arquivos pessoais.
- Não reverter, sobrescrever ou incluir em commits trabalho alheio sem autorização.
- Não instalar dependências, alterar configurações reais, encerrar sessões ou executar testes destrutivos na máquina principal sem autorização específica.
- Não delegar a subagentes sem solicitação do usuário ou instrução aplicável que autorize a delegação.
- Se requisitos e planejamento divergirem, preservar as decisões confirmadas e esclarecer a divergência antes de alterar o escopo.

## Arquitetura e implementação

- Seguir as etapas de PLANEJAMENTO.md, começando pela validação técnica.
- As propostas iniciais são Python 3, PySide6/Qt Widgets, presets JSON versionados e pacote nativo com PKGBUILD. Validar as escolhas antes de consolidá-las; não mudar a stack silenciosamente.
- Separar núcleo, serviços, adaptadores, armazenamento, segurança e interfaces.
- Não colocar regras de instalação ou manipulação de configurações diretamente nos componentes gráficos.
- Compartilhar a lógica entre GUI e terminal.
- Declarar capacidades e limites por adaptador; não prometer captura universal.
- Separar planejamento sem alterações, execução autorizada e verificação do resultado.
- Tornar operações reaplicáveis sem duplicações; pedir decisão quando não houver reaplicação segura.
- Atualizar a documentação ao concluir funcionalidades ou confirmar novas decisões.

## Segurança obrigatória

- Não copiar indiscriminadamente `~/.config`, a pasta pessoal ou perfis de aplicativos.
- Excluir segredos conhecidos; revisar conteúdo suspeito antes de exportar ou publicar.
- Não colocar senhas, tokens, chaves privadas, cookies, sessões, logs sensíveis ou backups no Git.
- Tratar presets importados como dados não confiáveis. Não executar comandos arbitrários definidos em manifestos.
- Validar caminhos, links simbólicos, arquivos compactados e destinos de escrita.
- Não executar a GUI ou todo o núcleo como root, nem construir pacotes AUR como root.
- Restringir componentes privilegiados a operações e destinos permitidos, com autorização explícita.
- Fazer backup antes de substituir configurações e não prometer rollback integral de pacotes.
- Não contornar problemas com atualizações parciais, dependências ignoradas ou substituições forçadas de pacotes.
- Não presumir que todo pacote externo aos repositórios veio do AUR.
- Tratar temas e widgets executáveis como código sujeito à revisão de confiança.
- Manter separados código da aplicação, presets públicos, backups e artefatos offline.
- Não alterar a visibilidade privada do repositório nem publicar presets automaticamente.

## Verificação

Comandos a partir da raiz (Python 3.11+, PySide6 6.6+ da série 6):

- Executar: `PYTHONPATH=src python -m configurador_linux`.
- Testes isolados do produto e do laboratório: `python -m unittest discover -s tests -v`.
- Build Python com setuptools e wheel disponíveis: `python -c 'from setuptools.build_meta import build_wheel; build_wheel("dist")'`. Com dependências de build já disponíveis, `makepkg` constrói o pacote nativo da raiz e `sudo pacman -U ./configurador-linux-1.0.0-1-any.pkg.tar.zst` o instala **somente com autorização**. O wheel não instala a integração PolicyKit. Não há lint configurado.
- Aceitação real: seguir `docs/validation/ETAPA_1.md` a `ETAPA_3.md` e `experiments/vms/README.md`. Não instalar dependências automaticamente nem confundir testes isolados com integração KDE.

Para alterações documentais:

1. Conferir referências, consistência entre requisitos e planejamento e ausência de segredos.
2. Executar `git diff --check` e revisar os arquivos novos e alterados.
3. Antes do commit, revisar `git diff --cached` e confirmar que somente as mudanças pretendidas estão staged.

Quando houver código:

- Registrar aqui os comandos reais de instalação, lint e testes assim que forem configurados.
- Executar verificações relacionadas ao escopo e comunicar claramente o que não foi executado.
- Usar diretórios temporários e simulações de comandos nos testes unitários.
- Executar instalações e alterações reais em VMs descartáveis com snapshots, não na máquina principal.
- Validar Arch/KDE e CachyOS/KDE separadamente; não confundir testes simulados com integração real.

## Política de commits — Conventional Commits

Ao concluir uma unidade coerente de trabalho autorizada, criar commit das próprias alterações verificadas, salvo se o usuário pedir explicitamente para não commitar. Não commitar mudanças incompletas, incluir trabalho alheio ou criar commits vazios apenas para cumprir essa orientação.

Formato obrigatório:

```text
tipo(escopo opcional): resumo
```

- Tipos: `feat`, `fix`, `docs`, `refactor`, `test`, `build`, `ci`, `chore`, `perf` e `revert`.
- Escolher o tipo pelo conteúdo. Documentação e instruções para agentes usam `docs`.
- Escopo é opcional; quando útil, usar nomes como `kde`, `presets`, `packages`, `gui`, `security` ou `agents`.
- Escrever o resumo em português, de maneira objetiva, preferencialmente no imperativo e sem ponto final.
- Preferir uma primeira linha com até 72 caracteres. Usar corpo para explicar motivação e limitações quando necessário.
- Para mudanças incompatíveis, usar `!` após o tipo/escopo e explicar a incompatibilidade com `BREAKING CHANGE:` no corpo.
- Manter commits pequenos e coerentes; separar mudanças sem relação.

Exemplos:

```text
docs: registra planejamento de implementação
docs(agents): define orientações e política de commits
feat(presets): valida o esquema do preset
fix(kde): preserva preferências não gerenciadas
test(packages): cobre pacotes de origem desconhecida
```

Antes de commitar, consultar `git status`, revisar o diff, executar as verificações disponíveis e adicionar caminhos explícitos em vez de incluir tudo indiscriminadamente.

Não alterar identidade Git, desabilitar hooks, usar `--no-verify`, reescrever commits existentes ou executar force push para contornar falhas. Investigar e informar impedimentos. Push, publicação, mudanças de branch e abertura de PR dependem do escopo autorizado; pedido de commit não implica pedido de push.

## Relato de conclusão

Informar arquivos e comportamentos alterados, verificações executadas, limitações e hash do commit criado. Distinguir commit local de mudanças enviadas ao GitHub.

## Manutenção das instruções

Este arquivo é a fonte canônica das orientações de contribuição. [CLAUDE.md](CLAUDE.md) orienta o Claude a ler este arquivo; evitar duplicar regras que possam divergir.
