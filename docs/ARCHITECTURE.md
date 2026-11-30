# Arquitetura

```text
src/
├── lua/bridge.lua                 roda dentro do EmuHawk; uma porta de controle por instância
└── rainbow_gradient/
    ├── core/contracts.py          Rect, ControllerCommand, Frame, Observation, RewardBreakdown, Transition,
    │                              EpisodeResult, Policy, GameAdapter
    ├── bridge/                    protocolo v1, servidor TCP loopback, memória nomeada, lançador do EmuHawk
    ├── perception/pipeline.py     crop da viewport, resize, cinza/RGB, FrameStack
    ├── games/rom.py               identificação da ROM N64 (ordem de bytes, região, SHA-1) sem copiar
    ├── games/mk64/                ações, adaptador, fonte de progresso (RAM verificada), ambiente Gymnasium
    ├── learning/reward.py         RewardOracle (genérico de corrida)
    ├── learning/evolution.py      MLP + GA/ES em NumPy, checkpoint e retomada
    ├── datasets/demonstrations.py gravação de demonstrações (npz + SQLite), split por sessão
    └── cli.py                     doctor, config, game validate, bridge smoke, preview, capture/controller test
src/desktop/RainbowGradient.Desktop   app Avalonia: Engine/ (localiza o motor, doctor, PreviewSession), ViewModels, Views
tests/desktop/                        xUnit + render headless (Skia) das telas reais
```

O desktop não importa nada do Python: roda o executável do `.venv` e lê JSON. O worker `preview` manda uma linha por
mensagem (`status`, `hello`, `frame`, `error`, `stopped`, campo `v` = 1), para quando lê `stop` ou o stdin fecha, e o
EmuHawk que ele abre fica num Job Object do Windows (morre junto com o worker). PNG em base64 só na prévia, limitada a
12 fps e com imagens pequenas; o caminho de treino usa a memória nomeada.

## Fluxo de um passo de treino

1. `MarioKart64Env.step(a)` → `MarioKart64.decode_action(a, player)` → botões e eixo reais do N64.
2. `BizHawkLink.step` manda `STEP id mask x y repeat 1`; o Lua aplica o comando por `repeat` frames só na porta da IA.
3. O Lua grava o PNG do core na memória nomeada e responde `OK id frame lag lagcount bytes`.
4. O Python lê a memória, decodifica, recorta a viewport do jogador e empilha frames → observação.
5. `RamProgressSource` lê o progresso (somente leitura) → `RewardOracle` → recompensa por termo e flags.

Observação e sinais privilegiados andam separados: o oráculo escreve em `info`, a policy só recebe o array de pixels.

## Decisões

- **Python para ML, .NET só para o desktop** (spec, seção 4). Desktop depois do spike (gate da seção 5).
- **Socket para comandos, memória nomeada para frames**: comando é texto curto; frame não passa por JSON/base64.
- **TOML para config** (`tomllib` da biblioteca padrão), JSON para settings locais: sem dependência extra.
- **Neuroevolução sobre encoder congelado** (média em blocos), não CNN inteira: milhões de parâmetros por GA não
  têm evidência de viabilidade aqui. Encoder treinado por BC poderá substituir, documentado como híbrido.
- **Sem mock fingindo integração**: `FakeLink` só nos testes do contrato Gymnasium; teste real fica SKIP/BLOCKED.
