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
| `security.py`, `images.py` | Campos públicos, leitura limitada, caminhos e normalização de imagens |
| `presets.py`, `storage.py` | Esquema v1, integridade, leitura e exportação exclusiva |
| `gui.py`, `gui_packages.py`, `__main__.py` | Fluxos Qt Widgets e ponto de entrada |

Na raiz, com Python 3.11+ e PySide6 `>=6.6,<7` já disponíveis:

```bash
PYTHONPATH=src python -m configurador_linux
python -m unittest discover -s tests -v
```

O `pyproject.toml` usa setuptools (68+) e declara o lançador `configurador-linux`.
Para gerar um wheel local com setuptools e wheel já disponíveis:

```bash
python -c 'from setuptools.build_meta import build_wheel; build_wheel("dist")'
```

Opcionalmente, **em um ambiente virtual preparado** com pip, setuptools, wheel e
PySide6, instalar o projeto com `python -m pip install --no-deps --no-build-isolation .`.
Não é necessário instalar para executar a partir do checkout. Para instalar
programas, a GUI precisa dos auxiliares e das ações PolicyKit incluídos no
[pacote nativo](../packaging/README.md), nunca de uma cópia editável elevada.
