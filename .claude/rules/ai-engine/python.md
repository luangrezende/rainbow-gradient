---
paths:
  - "**/*.py"
  - "**/pyproject.toml"
  - "**/requirements*.txt"
---

# Python
- Ambiente isolado (uv/venv); dependências travadas em `uv.lock` ou `requirements` com versão.
- `ruff check` e `ruff format`; tipagem nas fronteiras públicas e `mypy`/`pyright` quando configurado.
- `pytest` no módulo alterado; fixtures em vez de estado global.
- Segredo só por variável de ambiente ou cofre, nunca no código nem no repositório.
- Sem `except:` nu, sem `eval`/`exec` em entrada externa; I/O com timeout.
