# Rainbow Gradient

**Neural Rival**: adversários de corrida com pesos treináveis que veem o jogo pelos pixels, apertam botões de verdade
num controle emulado e melhoram com o próprio erro (aprendizado por reforço), com demonstrações e, depois, com
corridas contra você.

Foco atual: **jogos de SNES**. O primeiro é **Super Mario Kart** (Time Trial, Mario Circuit 1) no BizHawk. O motor é
genérico por console; o adaptador de Mario Kart 64 existe, mas está fora do foco por enquanto.

Nada de trajetória pré-programada, regra de direção disfarçada nem LLM escolhendo comando. Tudo roda local, sem
serviço de IA externo.

## Começar

Requisitos: Windows 10/11, Python 3.12, [uv](https://docs.astral.sh/uv/), .NET 11 SDK, BizHawk 2.11.x (EmuHawk) e a
ROM do seu próprio cartucho. O projeto nunca baixa, copia nem distribui ROM, BIOS ou savestate com material protegido.

```powershell
run.cmd                                         # sincroniza o motor, compila e abre o app desktop
uv run rainbow-gradient config set --emuhawk C:\caminho\EmuHawk.exe --rom "D:\roms\Super Mario Kart (USA).sfc"
uv run rainbow-gradient doctor                  # GPU, PyTorch, BizHawk, ROM reconhecida
uv run rainbow-gradient smk prepare             # savestate do GO (precisa do da largada)
uv run rainbow-gradient smk baseline --policy accelerate
uv run rainbow-gradient smk train --minutes 30  # PPO com telemetria; --resume <model.zip> continua
uv run rainbow-gradient smk eval --model <model.zip>
```

## O app

- **Overview:** diagnóstico real (motor, GPU, PyTorch, EmuHawk, ROM), pendências e o último treino comparado às
  baselines medidas.
- **Treino:** inicia, continua e para o treino; mostra ao vivo o que a rede vê, a probabilidade de cada ação, os
  botões apertados, o valor esperado e cada termo de recompensa e penalidade; curvas de checkpoints e recompensa por
  episódio (com as baselines) e a entropia por atualização.
- **Visão e decisões:** "Assistir a IA" põe o modelo mais treinado para dirigir em tempo real com a mesma leitura de
  decisão; "Só a câmera" mostra o jogo sem IA.

## Como funciona

```text
EmuHawk (BSNES)                              Python (rainbow_gradient)
 └─ src/lua/bridge.lua  ── TCP loopback ──▶  bridge.link         comandos curtos, ids correlacionados, timeout
        │ comm.mmfScreenshot()               perception          visão do piloto (metade de cima), 96x48, 4 quadros
        └──── memória nomeada (PNG) ───────▶ games.smk           9 ações discretas sobre B/Y/◀/▶ (R e A opcionais)
                                             games.ram_progress  checkpoint e volta lidos da RAM, só para pontuar
                                             learning.*          PPO (SB3), imitação, neuroevolução
                                             training.telemetry  arquivos que o desktop lê
```

- A rede recebe só pixels da visão do piloto. Checkpoint e volta (RAM, mapa verificado no jogo) só calculam a
  recompensa e as métricas.
- O EmuHawk aberto pelo motor fica sem som, sem o aviso de Administrador (config próprio) e num Job Object: morre
  junto com o worker.

Estado por requisito: [docs/IMPLEMENTATION-STATUS.md](docs/IMPLEMENTATION-STATUS.md). Arquitetura:
[docs/ARCHITECTURE.md](docs/ARCHITECTURE.md). BizHawk: [docs/BIZHAWK.md](docs/BIZHAWK.md).

## Uso responsável

Somente emulação e multiplayer local privado. Sem bots em partida pública, sem evasão de anti-cheat, sem escrever na
memória do jogo para dirigir, sem rewind, turbo ou savestate a favor da IA numa corrida contra humano.

## Licença

MIT. Os jogos e personagens pertencem aos respectivos donos; este projeto não inclui nenhum asset dos jogos.
