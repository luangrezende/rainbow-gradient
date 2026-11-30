# Arquitetura

```text
src/
├── lua/bridge.lua                 roda dentro do EmuHawk; só mexe nas portas de controle da IA
└── rainbow_gradient/
    ├── core/contracts.py          Rect, ControllerCommand, Frame, RewardBreakdown, Policy, GameAdapter
    ├── bridge/                    protocolo v1, servidor TCP loopback, memória nomeada, lançador do EmuHawk
    ├── perception/pipeline.py     crop da viewport, resize, cinza, FrameStack
    ├── games/
    │   ├── catalog.py             sistema do core → adaptador + percepção do jogo
    │   ├── race_env.py            ambiente Gymnasium genérico de corrida (reset por savestate, só treino)
    │   ├── ram_progress.py        mapa de RAM verificado (TOML) → sinais do oráculo, somente leitura
    │   ├── smk/adapter.py         Super Mario Kart: 9 ações sobre B/Y/◀/▶, viewports do Time Trial e do VS
    │   ├── mk64/                  Mario Kart 64 (parado: o foco é SNES)
    │   └── rom.py                 identificação de ROM N64 sem copiar
    ├── learning/                  RewardOracle, PPO (SB3), imitação (BC), neuroevolução (GA/ES)
    ├── training/
    │   ├── smk.py                 configuração do treino, currículo de largadas, episódio, resumo
    │   ├── telemetry.py           callback que grava o que o app mostra (live, episódios, atualizações)
    │   └── champion.py            Rival: avalia em 3 corridas e promove só quem bate o campeão
    ├── runtime/worker.py          canal JSON por linha dos workers do app (versão, stop, PNG)
    ├── datasets/demonstrations.py gravação de demonstrações (npz + SQLite), split por sessão
    └── cli/                       diagnostics (doctor, config, ponte, controle), smk (treino, Rival),
                                   workers (preview, watch, play)
src/desktop/RainbowGradient.Desktop   app Avalonia: Engine/ (motor, doctor, PreviewSession, telemetria), ViewModels, Views
tests/                                pytest (unidade, contrato e emulador real) e xUnit + render headless das telas
```

O desktop não importa nada do Python: roda o executável do `.venv` e lê JSON. Os workers `preview`, `smk watch` e
`smk play` mandam uma linha por mensagem (`status`, `hello`, `frame`, `error`, `stopped`, campo `v` = 1), param quando
leem `stop` ou o stdin fecha, e o EmuHawk que abrem fica num Job Object do Windows (morre junto com o worker). PNG em
base64 só para a tela, limitado a 12 fps; o caminho de treino usa a memória nomeada. O treino escreve arquivos na
pasta do run (`meta.json`, `live.json`, `episodes.jsonl`, `updates.jsonl`) que a tela Treino acompanha.

## Fluxo de um passo de treino

1. `RaceEnv.step(a)` → `SuperMarioKart.decode_action(a, player)` → botões reais do SNES.
2. `BizHawkLink.step` manda `STEP id mask x y repeat 1` (eixos zerados no SNES); o Lua aplica o comando por `repeat` frames só na porta da IA.
3. O Lua grava o PNG do core na memória nomeada e responde `OK id frame lag lagcount bytes`.
4. O Python lê a memória, decodifica, recorta a viewport do jogador e empilha frames → observação.
5. `RamProgressSource` lê o progresso (somente leitura) → `RewardOracle` → recompensa por termo e flags.

Observação e sinais privilegiados andam separados: o oráculo escreve em `info`, a policy só recebe o array de pixels.

## Corrida contra o Rival

`smk play` abre o EmuHawk com um config próprio que liga o controle 2 do BSNES, carrega a largada do Match Race e
passa a controlar só a porta 2. O P1 fica com o teclado ou o controle de quem joga. A policy do campeão recebe a
metade de baixo da tela (a visão do P2), decide pelo argmax e o jogo corre a 100%: sem savestate depois da largada,
sem RAM na decisão. Se a resposta atrasar mais que `--watchdog-ms`, o Lua solta o P2 e o jogo segue.

## Decisões

- **Python para ML, .NET só para o desktop** (spec, seção 4). Desktop depois do spike (gate da seção 5).
- **Socket para comandos, memória nomeada para frames**: comando é texto curto; frame não passa por JSON/base64.
- **TOML para config** (`tomllib` da biblioteca padrão), JSON para settings locais: sem dependência extra.
- **Neuroevolução sobre encoder congelado** (média em blocos), não CNN inteira: milhões de parâmetros por GA não
  têm evidência de viabilidade aqui. Encoder treinado por BC poderá substituir, documentado como híbrido.
- **Sem mock fingindo integração**: `FakeLink` só nos testes do contrato Gymnasium; teste real fica SKIP/BLOCKED.
