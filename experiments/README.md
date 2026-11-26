# Provas técnicas

Pasta reservada às provas da etapa 0 de [PLANO_DE_IMPLEMENTACAO.md](../PLANO_DE_IMPLEMENTACAO.md).

O [laboratório QEMU](vms/README.md) prepara discos, baixa ISOs com verificação SHA-256 e inicia VMs isoladas do armazenamento pessoal. As provas de KDE, GUI e autorização administrativa foram executadas nas duas distribuições instaladas. Resultados e limites estão no [registro da etapa 0](../docs/validation/ETAPA_0.md).

A [prova de GUI](gui/README.md) permite exercitar progresso, decisões, erros e cancelamento de uma tarefa simulada. Ainda não é a interface do produto.

As [provas de preferências KDE](kde/README.md) separam alterações reais nas VMs
de ensaios com arquivos sintéticos isolados.

- Validar KDE, GUI e pacman/yay antes de consolidar a arquitetura.
- Executar alterações reais apenas em VMs descartáveis com snapshots.
- Validar Arch/KDE e CachyOS/KDE separadamente.
- Não armazenar capturas reais, credenciais, logs sensíveis, pacotes ou imagens de VM no Git.
- Não transformar protótipos em funcionalidades oficialmente suportadas sem revisão e testes.

Consulte o [esquema de pastas](../docs/ESTRUTURA.md).
