# Testes

Pasta reservada aos testes que acompanharão a implementação. Não há suíte nem comandos de testes configurados neste momento.

Organização prevista:

- `unit/`: testes isolados com diretórios temporários e processos simulados.
- `integration/`: validação real em VMs descartáveis, separando Arch/KDE de CachyOS/KDE.
- `gui/`: fluxos da interface sem modificar o sistema de desenvolvimento.
- `fixtures/`: dados sintéticos e mínimos, sem segredos ou cópias de configurações pessoais.

Criar as subpastas junto dos testes correspondentes. Testes simulados não comprovam integração real; instalações e alterações de configurações não devem ocorrer na máquina principal.

Consulte os critérios em [REQUISITOS.md](../REQUISITOS.md) e o [esquema de pastas](../docs/ESTRUTURA.md).
