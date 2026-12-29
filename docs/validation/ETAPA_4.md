# Etapa 4 — presets avançados, histórico e terminal

## Escopo implementado

A etapa 4 amplia o núcleo compartilhado entre GUI e terminal, preservando a leitura e a compatibilidade dos presets simples `v1` produzidos nas etapas 1 a 3.

### 1. Perfis v2, precedência e composição (`profiles.py`, `presets.py`, `storage.py`)

- **Compatibilidade `v1`:** presets `schema_version: 1` continuam aceitos sem alteração por `presets.parse()`, `storage.load()` e `storage.load_resolved()`.
- **Esquema `v2` (`schema_version: 2`):** adiciona `profile`, `base` (`null` ou caminho relativo `.json` validado sem travessia `..`, sem links simbólicos e dentro da árvore permitida) e `removals` (`{"kde": [...], "programs": [...]}`).
- **Precedência fechada:** `base → variação → escolhas da execução`.
  - `modules.kde`: variação substitui apenas chaves explicitamente definidas; chaves omitidas permanecem herdadas da base.
  - `programs`: união determinística por nome único (ordenado por `name`); entradas com o mesmo nome na variação substituem as da base sem duplicação.
  - `removals`: remove explicitamente chaves herdadas de `kde` e programas herdados por `name`. É proibido definir e remover o mesmo item na mesma camada.
  - `resources`: mantém apenas o recurso PNG referenciado pelo `wallpaper` efetivo; papéis de parede substituídos ou removidos deixam de integrar o preset efetivo.
- **Herança circular:** cadeias de `base` são rastreadas até o limite de 16 níveis; qualquer ciclo (`A -> A`, `A -> B -> A`) ou link simbólico é recusado antes da composição.
- **Preset efetivo antes da aplicação:** tanto a GUI (`show_import`) quanto o terminal (`resolve`, `plan`, `apply`) materializam e exibem a cadeia de composição, a origem de cada item, os itens removidos e os avisos antes da prévia.

### 2. Recaptura explícita e comparação (`comparison.py`, `services.py`, `storage.py`)

- **CA-09 — Atualizar após mudanças locais:** `services.selection_from_preset()` mapeia os itens do preset anterior no inventário atual e informa ausências. `comparison.recapture()` gera a nova captura e produz o diff estruturado (`DiffItem`, `PresetDiff`) com adições, remoções e alterações em ambiente, preferências KDE, programas, metadados e remoções.
- **Atualização segura (`storage.update()`):** exige revisão prévia, verifica que o arquivo `.json` regular no disco não foi modificado externamente desde o carregamento (`O_NOFOLLOW`, substituição atômica em modo `0600`) e **não** executa commit automático no Git.

### 3. Histórico e comparação local no Git (`git_history.py`)

- **Consulta e comparação:** `git_history.history()` lista revisões locais de um arquivo `.json` versionado; `git_history.read_revision()` lê a revisão com limite de tamanho e valida integralmente via `presets.parse()` (tratando inclusive presets vindos do Git como entrada não confiável); `git_history.compare()` compara duas revisões ou uma revisão contra o arquivo atual no disco.
- **Commit explícito, nunca automático e sem push:** `git_history.commit_preset()` só executa mediante solicitação explícita do usuário, valida o `.json` e a mensagem (rejeitando padrões de segredos), recusa commit se houver outros arquivos em stage (evitando incluir backups ou logs) e nunca aciona `git push` ou remotos.

### 4. Interface de terminal (`cli.py`, `__main__.py`)

- Lançador `configurador-linux-cli` e `python -m configurador_linux <subcomando>` sobre os mesmos serviços da GUI (`diagnose`, `capture`, `resolve`, `diff`, `recapture`, `history`, `compare-git`, `commit-git`, `plan`, `apply`, `backups`, `restore`).
- Sem argumentos, `python -m configurador_linux` continua abrindo a GUI (`configurador-linux`).
- Os fluxos de `apply` e `restore` mantêm todas as travas de revisão, autorização separada (`--allow-official`, `--allow-aur-build`, `--allow-aur-install`), bloqueio de preferências em falha de programa e confirmação explícita de conflitos (`--replace-conflicts`).

## Verificações executadas

- `python -m unittest discover -s tests -v`: **69 testes isolados aprovados** (58 anteriores + 11 novos cobrindo perfis `v1`/`v2`, herança, ciclos, atualização segura, comparação, recaptura, histórico Git, CLI e fluxos da GUI em `offscreen`).
- `PYTHONPATH=src python -m configurador_linux --help` e `PYTHONPATH=src python -m configurador_linux.cli --help`: validados com todos os subcomandos listados.

## Aceitação em VMs — 29/12/2026

Executada em Arch Linux e CachyOS x86_64 com Plasma 6.8.3/Wayland, sobre o
código commitado da etapa 4 (`8de1574`) com a correção abaixo, sem os módulos
da etapa 5. Aprovado nas duas distribuições:

- captura real de base e variação, composição, recusa de ciclo e de link simbólico;
- prévia sem escrita, aplicação, reaplicação sem gravação, conflito e
  restauração byte a byte de `kdeglobals` pelo terminal;
- recaptura revisável, atualização, histórico e comparação em Git real, e
  recusa de commit com outro arquivo em stage;
- GUI com preset composto, prévia com os mesmos estados do terminal, aplicação,
  recaptura, histórico e commit local;
- instalação de `sl` pelo terminal (`extra` no Arch, `cachyos-extra-v3` no
  CachyOS), recusada sem `--allow-official` e autorizada no agente KDE. Foi
  usado o auxiliar administrativo do pacote 1.0.0 já instalado nos convidados.

**Defeito encontrado e corrigido:** o commit pela tela de histórico encerrava o
aplicativo (`QThread: Destroyed while thread is still running`), porque o retorno
da tarefa iniciava outra antes de a primeira terminar.

Não exercitados: papel de parede em preset v2, AUR pelo terminal e reconstrução
do pacote nativo com o código da etapa 4.

Para repetir, somente em convidado descartável com snapshot, a partir da raiz e
com um diretório que ainda não exista:

```bash
PYTHONPATH=src python experiments/presets/acceptance.py /caminho/novo
```

## Limitações conhecidas

- Os testes isolados executados no host usam inventário, destino (`FakeDestination`), repositórios Git temporários e plataforma Qt `offscreen`; não substituem a aceitação em sessão real descrita acima.
- Sem identidade Git configurada, o commit é recusado com uma mensagem genérica, que não indica a causa.
- Uso offline (etapa 6), ampliação de cobertura KDE/aplicativos (etapa 5) e outras distribuições (etapa 7) permanecem pendentes.
