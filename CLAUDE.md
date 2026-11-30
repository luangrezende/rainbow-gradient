# rainbow-gradient

## Comandos
- Build: `uv sync --extra ml` (motor) e `dotnet build RainbowGradient.slnx` (desktop, `DOTNET_CLI_USE_MSBUILD_SERVER=0`)
- Testes: `uv run pytest` (com emulador ficam SKIP = BLOCKED sem ROM) e `dotnet test RainbowGradient.slnx` (inclui render headless em `bin/.../renders`)
- Lint: `uv run ruff check . ; uv run ruff format --check .`; .NET com warnings como erro
- Rodar: `run.cmd` (sync, build Release em `artifacts\build-temp`, troca `artifacts\app` só se compilou e o app está fechado, abre)
- Integração real: `uv run rainbow-gradient config set --emuhawk <EmuHawk.exe> --rom <rom>`, depois `capture test` e `controller test --player 2`
- SMK: `rainbow-gradient smk prepare|baseline|train|eval|curriculum|promote|champion|watch|play` (treino com
  `--minutes`; `stop` na pasta do run para; `--resume champion` continua do Rival)
- CI: `.github/workflows/ci.yml` (ruff + pytest sem o extra ml; build e testes .NET)

## Arquitetura e convenções
**Foco do dono: só jogos de SNES por enquanto.** Primeiro jogo: Super Mario Kart (USA), Time Trial, Mario Circuit 1.
O adaptador MK64 fica parado; nada novo para N64 sem o dono pedir.
Spec mestre: "NEURAL RIVAL" (seções 1–19), resumida por requisito com estado e evidência em
`docs/IMPLEMENTATION-STATUS.md`; o original vai em `docs/SPEC.md` quando o dono salvar.
- `src/lua/bridge.lua` roda no EmuHawk; `src/rainbow_gradient/bridge` é o servidor TCP loopback + memória nomeada.
- Desktop `src/desktop/RainbowGradient.Desktop` (.NET 11, Avalonia 12.1.5, tokens do My Buddy copiados, sem dependência
  dele) fala com o motor só por processo: `rainbow-gradient --json doctor`, os workers `preview`, `smk watch` e
  `smk play` (JSON por linha, v1, `runtime/worker.py`) e os arquivos do treino na pasta do run.
- CLI em `src/rainbow_gradient/cli/`: `diagnostics`, `smk`, `workers`; cada módulo registra os próprios subcomandos.
- EmuHawk aberto pelo motor fica num Job Object: morre junto com o worker, nunca órfão.
- Policy só recebe pixels da própria viewport; sinal privilegiado (RAM) só no RewardOracle, nunca na observação.
- Fatos do BizHawk vêm do código-fonte da tag usada (`docs/BIZHAWK.md`), não de suposição.
- Dados locais em `%LOCALAPPDATA%\RainbowGradient` (ou `RAINBOW_GRADIENT_HOME`); nada disso entra no Git.

## Regras de negócio e restrições
- ROM, BIOS e savestate com material protegido nunca no Git nem baixados de fonte não autorizada.
- Nenhum endereço de RAM sem verificação na ROM/core em uso (`verified`, `rom_sha1`, `provenance`).
- Sem escrita na memória do jogo para dirigir, sem rewind/savestate/turbo a favor da IA em corrida contra humano.
- Mock de emulador só em teste de infraestrutura e rotulado; integração real sem emulador é BLOCKED, nunca PASS.
- Só controlar a porta do jogador da IA (`joypad.set(t, player)`); watchdog solta só essa porta.

<!-- BEGIN:ai-engine-tools -->
## AI Engine Tools
Hub (stable). Perfis: minimal, python. Stack: csharp, python, dotnet-desktop.
Núcleo no CLAUDE.md do usuário; regras por caminho em `.claude/rules/ai-engine/` (carregam só ao tocar arquivo compatível).
Pendências: `aet pending add`. Checkpoint de tarefa longa: `.claude/session/checkpoint.md`.
Regra de negócio, decisão e comando deste projeto ficam fora deste bloco.
<!-- END:ai-engine-tools -->
