# Testes

## Laboratório da etapa 0

Com Python 3.11+, executar na raiz:

```bash
python -m unittest discover -s tests -v
```

`test_vm_lab.py` cobre caminhos inseguros, preservação de arquivos existentes,
integridade da ISO e argumentos QEMU sem executar comandos reais de alteração.
São testes do laboratório, não do futuro núcleo/GUI nem integração real KDE.

`test_guest_inventory.py` cobre diagnóstico com comandos simulados e exclusão
de identificadores diretos. `test_gui_probe.py` exercita a prova PySide6 em modo
offscreen, sem comandos externos; é ignorado quando PySide6 está ausente.

Os testes da aplicação acompanharão sua implementação; ainda não há suíte do produto.

Organização prevista:

- `unit/`: testes isolados com diretórios temporários e processos simulados.
- `integration/`: validação real em VMs descartáveis, separando Arch/KDE de CachyOS/KDE.
- `gui/`: fluxos da interface sem modificar o sistema de desenvolvimento.
- `fixtures/`: dados sintéticos e mínimos, sem segredos ou cópias de configurações pessoais.

Criar as subpastas junto dos testes correspondentes. Testes simulados não comprovam integração real; instalações e alterações de configurações não devem ocorrer na máquina principal.

Consulte os critérios em [REQUISITOS.md](../REQUISITOS.md) e o [esquema de pastas](../docs/ESTRUTURA.md).
