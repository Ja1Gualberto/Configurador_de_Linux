# Desenvolvimento da captura

O pacote `configurador_linux` contém captura, aplicação e instalação de programas:

| Módulo | Responsabilidade |
| --- | --- |
| `core.py` | Ambiente, capacidades, inventário e seleção |
| `adapters.py` | Consultas de leitura ao sistema, ao pacman e ao Plasma |
| `services.py` | Descoberta e composição do preset revisável |
| `application.py` | Prévia, decisões, execução, verificação e recuperação |
| `programs.py` | Prévia do pacman, obtenção e revisão de receitas com yay, construção AUR e verificação |
| `package_bridge.py` | Protocolo fechado e validado de instalação via PolicyKit |
| `kde_apply.py`, `qt_state.py` | Escrita restrita e verificação em novo cliente Qt |
| `local_state.py` | Backups, trava e substituição de arquivos locais |
| `module_specs.py`, `module_adapters.py` | Preferências permitidas dos módulos da etapa 5 e sua leitura e gravação |
| `structured.py`, `live.py` | Valores estruturados validados e áreas aplicadas por serviços: Plasma, KWin, KScreen, áudio, bloqueio e login |
| `selection.py` | Lista de seleção em seções, com marcação em grupo |
| `gallery.py` | Galeria dos presets de `presets/`, com prévia ilustrativa |
| `references.py` | Comparação com uma referência fornecida pelo usuário |
| `security.py`, `images.py` | Campos públicos, leitura limitada, caminhos e normalização de imagens |
| `presets.py`, `profiles.py`, `storage.py` | Esquemas v1/v2, composição de perfis, integridade, leitura e atualização exclusiva |
| `comparison.py`, `git_history.py` | Comparação estruturada, recaptura revisável e histórico/commit explícito no Git local |
| `gui.py`, `home.py`, `gui_packages.py`, `cli.py`, `__main__.py` | Fluxos Qt Widgets, tela inicial e de carregamento, interface de terminal e ponto de entrada |

Na raiz, com Python 3.11+ e PySide6 `>=6.6,<7` já disponíveis:

```bash
PYTHONPATH=src python -m configurador_linux
PYTHONPATH=src python -m configurador_linux --help
python -m unittest discover -s tests -v
```

O `pyproject.toml` usa setuptools (68+) e declara os lançadores `configurador-linux` (GUI) e `configurador-linux-cli` (terminal).
Para gerar um wheel local com setuptools e wheel já disponíveis:

```bash
python -c 'from setuptools.build_meta import build_wheel; build_wheel("dist")'
```

Opcionalmente, **em um ambiente virtual preparado** com pip, setuptools, wheel e
PySide6, instalar o projeto com `python -m pip install --no-deps --no-build-isolation .`.
Não é necessário instalar para executar a partir do checkout. Para instalar
programas, a GUI precisa dos auxiliares e das ações PolicyKit incluídos no
[pacote nativo](../packaging/README.md), nunca de uma cópia editável elevada.
