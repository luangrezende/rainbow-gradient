# Contribuindo

## Ambiente

```powershell
uv sync --extra ml        # motor + PyTorch/SB3 (sem --extra ml: só o que roda sem GPU)
dotnet build SnesGym.slnx
```

Para a integração real: BizHawk 2.11.x (`uv run snes-gym config set --emuhawk <EmuHawk.exe>`) e a ROM do **seu**
cartucho num jogo (`uv run snes-gym game new --name <nome> --rom <rom>`). ROM, BIOS e savestate nunca entram no Git.

## Antes de abrir um PR

```powershell
uv run ruff check . ; uv run ruff format --check .
uv run pytest                     # sem emulador/ROM, os testes reais ficam SKIP (BLOCKED), nunca PASS
dotnet test SnesGym.slnx    # inclui o render headless das telas
```

- Commits no formato Conventional Commits (`feat: ...`, `fix(bridge): ...`).
- Endereço de RAM novo num preset (`configs/games/`) só com `rom_sha1` e a procedência em `notes` (como foi achado).
- A policy recebe só pixels da própria viewport; RAM serve apenas à recompensa e às métricas.
- Mock de emulador só em teste de infraestrutura, rotulado. Integração sem emulador é BLOCKED.
- Comentário só para o porquê que o código não mostra.
