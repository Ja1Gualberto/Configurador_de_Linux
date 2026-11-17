# Prova de GUI — etapa 0

`probe.py` é uma prova isolada de PySide6/Qt Widgets, não a interface do produto.
Executa uma tarefa **simulada** de quatro segundos em QThread, apresenta
progresso, pergunta antes de iniciar e permite erro/cancelamento controlados.
Não captura/aplica preferências, não instala pacotes e não pede senha.

## Executar nas duas VMs

Somente em VM descartável autorizada, com sessão KDE aberta e snapshot:

```bash
sudo pacman -Syu --needed python python-pyside6
python experiments/gui/probe.py
```

O primeiro comando atualiza **o convidado**, nunca deve ser executado no host
para esta prova. Executar a GUI como usuário comum; o script recusa root e
ambientes que `systemd-detect-virt --vm` não reconheça como virtualizados.
Essa checagem é uma proteção contra engano, não uma barreira de segurança.

Verificar manualmente em cada distribuição:

1. Responder **Não** e conferir que a tarefa não inicia.
2. Iniciar normalmente; mover a janela durante o progresso até 100%.
3. Marcar falha e conferir o aviso em 40%, sem travar a janela.
4. Cancelar durante a execução e iniciar novamente.
5. Tentar fechar durante a tarefa; aguardar cancelamento e fechar novamente.

Registrar versões PySide6/Qt, distribuição e sessão em
[ETAPA_0.md](../../docs/validation/ETAPA_0.md). Há um teste automatizado offscreen
em `tests/test_gui_probe.py`, que simula a detecção da VM e decisões humanas,
sem executar comandos externos. Ele é ignorado se PySide6 não estiver instalado.
Isso não substitui validar a janela na sessão gráfica real dos dois convidados.
