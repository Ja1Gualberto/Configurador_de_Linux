# Empacotamento e integrações

Pasta reservada às receitas de distribuição nativa e às integrações. O [build do pacote Python](../src/README.md) usa `pyproject.toml` na raiz. Não há PKGBUILD nem componente administrativo do produto na etapa 1.

Organização prevista, sujeita à validação técnica:

- `arch/`: PKGBUILD e arquivos específicos do empacotamento inicial, validado em Arch e CachyOS.
- `integrations/`: lançador desktop e arquivos da integração administrativa restrita.

Não armazenar pacotes binários, artefatos AUR ou conjuntos offline aqui. Não executar a GUI como root nem carregar código de uma cópia editável do projeto em processos privilegiados. A construção de pacotes AUR também não poderá ocorrer como root.

Consulte [PLANEJAMENTO.md](../PLANEJAMENTO.md) e o [esquema de pastas](../docs/ESTRUTURA.md).
