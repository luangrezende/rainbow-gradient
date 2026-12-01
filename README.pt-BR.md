# Rainbow Gradient

[English](README.md)

[![CI](https://github.com/luangrezende/rainbow-gradient/actions/workflows/ci.yml/badge.svg)](https://github.com/luangrezende/rainbow-gradient/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

**Neural Rival**: um rival de corrida que aprende a pilotar sozinho. Ele vê o jogo só pelos pixels, aperta botões de
verdade num controle emulado, melhora com o próprio erro (aprendizado por reforço) e depois corre contra você no
modo de 2 jogadores.

Hoje o jogo é **Super Mario Kart** (SNES), Mario Circuit 1, no [BizHawk](https://tasvideos.org/BizHawk). Nada de
trajetória pré-programada, regra de direção escondida nem LLM escolhendo comando. Tudo roda local, numa GPU comum.

![IA dirigindo: o que a rede vê, a probabilidade de cada ação, o botão apertado e a recompensa](docs/images/watch-ai.png)

## O que ele já faz

- **Aprende do zero no jogo real** com PPO: a baseline que só acelera bate na primeira curva; o Rival fecha as 5 voltas da Mario
  Circuit 1 em ~80 s.
- **Aprende a não cortar pela areia**: o atalho pela areia era mais curto, então a recompensa deixou de pagar o
  progresso feito fora da pista. O tempo na areia caiu de ~19% para ~9%.
- **Mantém um Rival**: cada treino termina com 3 corridas de avaliação contra o campeão atual; só vira o novo Rival
  quem é mais rápido sem viver na areia. As versões antigas ficam guardadas.
- **Corre contra você**: Match Race de 2 jogadores, você no P1 com teclado ou controle, o Rival no P2 vendo só a
  metade dele da tela, a 100% de velocidade, sem savestate e sem ler a memória do jogo para decidir.
- **Mostra tudo o que acontece**: um app desktop exibe o que a rede vê, a decisão a cada instante, cada termo de
  recompensa e penalidade e a evolução episódio a episódio.

## O app

| Treino ao vivo | Evolução |
|---|---|
| ![Tela Treino: decisão da rede ao vivo](docs/images/training-live.png) | ![Gráficos de checkpoints, recompensa, areia e entropia por episódio](docs/images/training-charts.png) |

| Corrida contra o Rival | Overview |
|---|---|
| ![Match Race: você no P1, o Rival no P2](docs/images/versus.png) | ![Diagnóstico real do ambiente e o Rival atual](docs/images/overview.png) |

- **Overview:** diagnóstico real (motor, GPU, PyTorch, EmuHawk, ROM), o Rival atual e as pendências abertas.
- **Treino:** inicia, continua do Rival e para o treino; mostra a decisão da rede ao vivo e as curvas de todos os
  treinos encadeados, com as baselines medidas como referência.
- **Visão e decisões:** "Correr contra o Rival", "Assistir a IA" (o Rival dirigindo o Time Trial) e "Só a câmera".

## Início rápido

Requisitos: Windows 10/11, GPU NVIDIA (recomendado), Python 3.12, [uv](https://docs.astral.sh/uv/), .NET 11 SDK,
BizHawk 2.11.x e a ROM do **seu** cartucho de Super Mario Kart (USA). O projeto nunca baixa, copia nem distribui ROM,
BIOS ou savestate.

```powershell
run.cmd                                         # instala o motor, compila e abre o app
uv run rainbow-gradient config set --emuhawk C:\BizHawk\EmuHawk.exe --rom "D:\roms\Super Mario Kart (USA).sfc"
uv run rainbow-gradient doctor                  # GPU, PyTorch, BizHawk, ROM reconhecida
```

O treino começa de um savestate seu na largada do Time Trial (`smk-mc1-tt-start.State` na pasta de dados):

```powershell
uv run rainbow-gradient smk prepare             # savestate do GO a partir do da largada
uv run rainbow-gradient smk baseline --policy accelerate
uv run rainbow-gradient smk train --minutes 30  # PPO com telemetria; --resume champion continua do Rival
uv run rainbow-gradient smk champion            # o Rival atual e o histórico de promoções
uv run rainbow-gradient smk play                # você no P1 contra o Rival no P2
```

Os dados (configuração, savestates, treinos, Rival) ficam em `%LOCALAPPDATA%\RainbowGradient` ou em
`RAINBOW_GRADIENT_HOME`.

## Como funciona

```text
EmuHawk (BSNES)                              Python (rainbow_gradient)
 └─ src/lua/bridge.lua  ── TCP loopback ──▶  bridge              comandos curtos, ids correlacionados, timeout
        │ comm.mmfScreenshot()               perception          visão do piloto, 96x48 em cinza, 4 quadros
        └──── memória nomeada (PNG) ───────▶ games.smk           9 ações: ◀/reto/▶ × acelera/solta/freia
                                             games.ram_progress  checkpoint, volta e chão lidos da RAM, só para pontuar
                                             learning            RewardOracle, PPO (SB3), imitação, neuroevolução
                                             training            treino, telemetria e o Rival
Desktop (.NET 11 + Avalonia) ◀── JSON por linha / arquivos do treino ──┘
```

- **A rede só recebe pixels** da visão do próprio piloto. Checkpoint, volta e tipo de chão vêm de um mapa de RAM
  verificado no jogo (com SHA-1 da ROM e procedência) e servem só para calcular a recompensa e as métricas.
- **Recompensa auditável por termo:** progresso na pista, checkpoint, volta, tempo, contramão, parado e areia. O app
  mostra cada termo a cada passo.
- **Currículo de largadas:** além da largada, o treino sorteia pontos no meio da pista antes da curva em que a IA
  mais errava. Avaliação e corrida contra você largam sempre do início.
- **O EmuHawk aberto pelo motor** fica sem som e num Job Object do Windows: morre junto com o processo que o abriu.

Mais detalhes: [arquitetura](docs/ARCHITECTURE.md), [estado por requisito](docs/IMPLEMENTATION-STATUS.md) e
[notas do BizHawk](docs/BIZHAWK.md).

## Desenvolvimento

```powershell
uv sync --extra ml
uv run ruff check . ; uv run ruff format --check .
uv run pytest                     # sem emulador/ROM, os testes reais ficam SKIP, nunca PASS
dotnet test RainbowGradient.slnx  # inclui o render headless das telas
```

Veja [CONTRIBUTING.md](CONTRIBUTING.md).

## Uso responsável

Somente emulação e multiplayer local privado. Sem bots em partida pública, sem evasão de anti-cheat, sem escrever na
memória do jogo para dirigir, sem rewind, turbo ou savestate a favor da IA numa corrida contra humano.

## Licença

[MIT](LICENSE). Super Mario Kart e seus personagens pertencem à Nintendo. Este repositório não contém ROM nem assets
dos jogos; as capturas em `docs/images` mostram o jogo rodando no emulador só para ilustrar o projeto.
