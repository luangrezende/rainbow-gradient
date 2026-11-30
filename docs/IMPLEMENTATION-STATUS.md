# Estado da implementação

Níveis: PASS (rodou e passou), PASS mock (infra com emulador falso), Validado no app, BLOCKED, NOT RUN, NOT STARTED.
Foco atual do dono: **só SNES**. Primeiro jogo: Super Mario Kart (USA), Time Trial, Mario Circuit 1. Atualizado em
2026-11-30.

## Evidência desta rodada

| O quê | Resultado |
|---|---|
| `uv run pytest` | 82 passed, 1 skipped (o do MK64: BLOCKED, fora do foco) |
| `dotnet test RainbowGradient.slnx` | 11 passed (render headless de Overview, Treino e Visão sem erro de binding) |
| `ruff check` / `ruff format --check` | limpos |
| Ponte com core real (BSNES, ROM do dono sha1 `47e103d8…163b`) | `repeat=4` avança 4 frames; tempo real a ~60 fps (RTT 16 ms) |
| Controle real | P1 navega os menus até o Time Trial; comandos no P2 não movem o kart do P1 (teste real) |
| Determinismo | duas rodadas do mesmo savestate: 0 de 8.192 bytes de WRAM diferentes |
| Mapa de RAM | checkpoint `0x10C0` (achado por varredura) e volta `0x10C1` (Data Crystal) verificados no trecho inicial; volta completa pendente (PEND-007) |
| Baselines (800%, ~108 passos/s) | só acelera: 3 checkpoints (bate na 1ª curva); aleatória: mediana 0 |
| PPO, 1º treino (19 min, 127.976 passos, 505 episódios, GPU) | média de checkpoints por quinto do treino: 0,1 → 1,5 → 5,1 → 8,6 → 9,8; máximo 24 de 30 |
| Avaliação determinística do modelo | 9 checkpoints (3× a melhor baseline); 3 episódios idênticos = uma medida, não três amostras |
| Treino iniciado pelo app (continuação) | tela Treino ao vivo com 135.629 passos, ~111 passos/s, melhor episódio 25 de 30 |
| Worker "Assistir a IA" | 60 frames com decisão, ação mais provável escolhida, saída limpa, EmuHawk fechado |

## Por seção da spec (adaptada ao SNES)

| Seção | Requisito | Estado | Evidência / próximo passo |
|---|---|---|---|
| 4 | Contratos, IPC versionado, loopback, ids correlacionados | PASS | `test_protocol.py`, `test_link.py`, ponte real |
| 5 | Emulador real, captura, comandos, reset por savestate, determinismo | PASS real (SNES) | testes `test_emulator.py`, dumps |
| 5.7 | P1 humano e P2 IA simultâneos | parcial | isolamento de portas provado; VS 2P não montado (PEND-008) |
| 5.8 | Queda da conexão, input neutro, encerramento | PASS | Job Object; watchdog do Lua; parada por arquivo |
| 6 | Percepção só da visão do piloto | PASS | crop metade de cima medido no frame real; mapa de baixo fica fora |
| 6 | Ver o que a rede vê | Validado no app | telas Treino e Visão |
| 7 | Ações reais do SNES (◀/▶ × acelera/solta/freia; pulo e item opcionais) | PASS | `test_smk.py`, controle real |
| 8 | Recompensa auditável por termo, sem sinal privilegiado na observação | PASS real | progresso, checkpoint, volta, tempo, contramão, parado |
| 9 | Demonstrações e Behavior Cloning | PASS sintético | falta gravar demonstrações suas no SMK |
| 10 | PPO real com retomada | PASS real | 1º treino + continuação pelo app |
| 11 | Neuroevolução | PASS (Acrobot) | não rodada no SMK ainda |
| 12 | Rivais persistentes, champion/challenger | NOT STARTED | PEND-006 |
| 13 | Paralelo, limites de recurso | NOT STARTED | uma instância a ~110 passos/s hoje |
| 14 | Desktop: Overview, Treino, Visão | Validado no app | demais telas PEND-006 |
| 15 | Baselines e avaliação reprodutível | PASS | `smk baseline`, `smk eval`, relatórios em `<dados>/reports` |
| 16 | CLI | PASS | `doctor`, `config`, `game validate`, `bridge smoke`, `preview`, `smk prepare/baseline/train/eval/watch` |

## Próximo passo

1. Deixar o treino ir mais longe (volta completa) e então provar o mapa numa volta (PEND-007).
2. Gravar demonstrações suas no SMK → BC → PPO a partir do BC, comparado ao PPO puro.
3. VS 2P (PEND-008): calibrar viewports e a IA no P2 contra você.
