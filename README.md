# Rainbow Gradient

[Português](README.pt-BR.md)

[![CI](https://github.com/luangrezende/rainbow-gradient/actions/workflows/ci.yml/badge.svg)](https://github.com/luangrezende/rainbow-gradient/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

**Neural Rival**: a racing rival that teaches itself to drive. It sees the game only through its pixels, presses real
buttons on an emulated controller, improves from its own mistakes (reinforcement learning) and then races you in
2-player mode.

The game today is **Super Mario Kart** (SNES), Mario Circuit 1, on [BizHawk](https://tasvideos.org/BizHawk). No
pre-programmed racing line, no hidden steering rules and no LLM picking commands. Everything runs locally on an
ordinary GPU.

![The AI driving: what the network sees, the probability of each action, the button pressed and the reward](docs/images/watch-ai.png)

## What it does today

- **Learns from scratch on the real game** with PPO: the accelerate-only baseline crashes at the first corner; the
  Rival finishes the 5 laps of Mario Circuit 1 in ~80 s.
- **Learns not to cut through the sand**: the sand shortcut was shorter, so the reward stopped paying for progress
  made off the track. Time on sand dropped from ~19% to ~9%.
- **Keeps a Rival**: every training run ends with 3 evaluation races against the current champion; only a driver that
  is faster without living on the sand becomes the new Rival. Older versions are kept.
- **Races against you**: 2-player Match Race, you on P1 with keyboard or gamepad, the Rival on P2 seeing only its own
  half of the screen, at 100% speed, with no savestates and without reading game memory to decide.
- **Shows everything that happens**: a desktop app displays what the network sees, its decision at every moment,
  each reward and penalty term and the progress episode by episode.

## The app

| Live training | Progress |
|---|---|
| ![Training screen: the network's live decision](docs/images/training-live.png) | ![Charts of checkpoints, reward, sand and entropy per episode](docs/images/training-charts.png) |

| Race against the Rival | Overview |
|---|---|
| ![Match Race: you on P1, the Rival on P2](docs/images/versus.png) | ![Real environment diagnostics and the current Rival](docs/images/overview.png) |

- **Overview:** real diagnostics (engine, GPU, PyTorch, EmuHawk, ROM), the current Rival and open issues.
- **Training:** starts, resumes from the Rival and stops training; shows the network's live decision and the curves of
  all chained runs, with the measured baselines as reference.
- **Vision and decisions:** "Race the Rival", "Watch the AI" (the Rival driving Time Trial) and "Camera only".

## Getting started

Requirements: Windows 10/11, NVIDIA GPU (recommended), Python 3.12, [uv](https://docs.astral.sh/uv/), .NET 11 SDK,
BizHawk 2.11.x and the ROM of **your own** Super Mario Kart (USA) cartridge. The project never downloads, copies or
distributes ROMs, BIOS files or savestates.

```powershell
run.cmd                                         # installs the engine, builds and opens the app
uv run rainbow-gradient config set --emuhawk C:\BizHawk\EmuHawk.exe --rom "D:\roms\Super Mario Kart (USA).sfc"
uv run rainbow-gradient doctor                  # GPU, PyTorch, BizHawk, ROM recognized
```

Training starts from your own savestate at the Time Trial start line (`smk-mc1-tt-start.State` in the data folder):

```powershell
uv run rainbow-gradient smk prepare             # GO savestate from the start-line one
uv run rainbow-gradient smk baseline --policy accelerate
uv run rainbow-gradient smk train --minutes 30  # PPO with telemetry; --resume champion continues from the Rival
uv run rainbow-gradient smk champion            # the current Rival and the promotion history
uv run rainbow-gradient smk play                # you on P1 against the Rival on P2
```

Data (configuration, savestates, runs, Rival) lives in `%LOCALAPPDATA%\RainbowGradient` or in
`RAINBOW_GRADIENT_HOME`.

## How it works

```text
EmuHawk (BSNES)                              Python (rainbow_gradient)
 └─ src/lua/bridge.lua  ── TCP loopback ──▶  bridge              short commands, correlated ids, timeout
        │ comm.mmfScreenshot()               perception          driver's view, 96x48 grayscale, 4 frames
        └──── named memory (PNG) ──────────▶ games.smk           9 actions: ◀/straight/▶ × accelerate/coast/brake
                                             games.ram_progress  checkpoint, lap and surface read from RAM, scoring only
                                             learning            RewardOracle, PPO (SB3), imitation, neuroevolution
                                             training            training, telemetry and the Rival
Desktop (.NET 11 + Avalonia) ◀── JSON lines / run files ───────────────┘
```

- **The network only gets pixels** from its own driver's view. Checkpoint, lap and surface type come from a RAM map
  verified in the game (with the ROM's SHA-1 and provenance) and are used only to compute the reward and the metrics.
- **Reward auditable term by term:** track progress, checkpoint, lap, time, wrong way, stopped and sand. The app shows
  each term at every step.
- **Start-point curriculum:** besides the start line, training samples points mid-track before the corner where the AI
  failed most. Evaluation and races against you always start from the beginning.
- **The EmuHawk launched by the engine** is muted and runs inside a Windows Job Object: it dies together with the
  process that opened it.

More details: [architecture](docs/ARCHITECTURE.md), [status per requirement](docs/IMPLEMENTATION-STATUS.md) and
[BizHawk notes](docs/BIZHAWK.md).

## Development

```powershell
uv sync --extra ml
uv run ruff check . ; uv run ruff format --check .
uv run pytest                     # without emulator/ROM the real tests are SKIP, never PASS
dotnet test RainbowGradient.slnx  # includes the headless render of the screens
```

See [CONTRIBUTING.md](CONTRIBUTING.md).

## Responsible use

Emulation and private local multiplayer only. No bots in public matches, no anti-cheat evasion, no writing to game
memory to drive, no rewind, turbo or savestates in the AI's favor in a race against a human.

## License

[MIT](LICENSE). Super Mario Kart and its characters belong to Nintendo. This repository contains no ROMs or game
assets; the screenshots in `docs/images` show the game running in the emulator only to illustrate the project.
