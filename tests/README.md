# Testes

## Verificação local

Com Python 3.11+ e PySide6 disponíveis, executar na raiz:

```bash
python -m unittest discover -s tests -v
```

`test_vm_lab.py` cobre caminhos inseguros, preservação de arquivos existentes,
integridade da ISO e argumentos QEMU sem executar comandos reais de alteração.
São testes do laboratório, não uma integração real KDE.

`test_guest_inventory.py` cobre diagnóstico com comandos simulados e exclusão
de identificadores diretos. `test_gui_probe.py` exercita a prova PySide6 em modo
offscreen, sem comandos externos; é ignorado quando PySide6 está ausente.

`test_capture.py` cobre seleção e revisão na GUI offscreen, origem de pacotes,
captura de cores efetivas sem referência, exclusões, imagens sem metadados,
validação do esquema e exportação sem sobrescrita. Não consulta o KDE real.
A [aceitação da etapa 1](../docs/validation/ETAPA_1.md) usa o produto em sessões
Wayland reais e verifica a preservação dos arquivos de origem.

`test_apply.py` exercita prévia sem gravação, consentimento, revalidação,
falhas de backup, recuperação e caminhos inseguros com um destino simulado.
A [aceitação da etapa 2](../docs/validation/ETAPA_2.md) exercita a aplicação
e a recuperação reais apenas nas VMs.

`test_programs.py` verifica a prévia da transação, aprovações independentes,
revalidação de dependências, protocolo privilegiado e inspeção de pacotes
com arquivos e comandos sintéticos. A [aceitação da etapa 3](../docs/validation/ETAPA_3.md)
usa o pacote nativo e o PolicyKit real nas VMs.

Organização prevista:

- `unit/`: testes isolados com diretórios temporários e processos simulados.
- `integration/`: validação real em VMs descartáveis, separando Arch/KDE de CachyOS/KDE.
- `gui/`: fluxos da interface sem modificar o sistema de desenvolvimento.
- `fixtures/`: dados sintéticos e mínimos, sem segredos ou cópias de configurações pessoais.

Criar as subpastas junto dos testes correspondentes. Testes simulados não comprovam integração real; instalações e alterações de configurações não devem ocorrer na máquina principal.

Consulte os critérios em [REQUISITOS.md](../REQUISITOS.md) e o [esquema de pastas](../docs/ESTRUTURA.md).
