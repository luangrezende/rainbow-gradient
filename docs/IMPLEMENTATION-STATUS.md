# Estado da implementação

Níveis: PASS (rodou e passou), PASS mock (infra com emulador falso), Validado no app, BLOCKED, NOT RUN, NOT STARTED.
Foco atual do dono: **só SNES**. Primeiro jogo: Super Mario Kart (USA), Time Trial, Mario Circuit 1. Atualizado em
2026-11-30.

## Evidência desta rodada

| O quê | Resultado |
|---|---|
| `uv run pytest -m "not emulator"` | 100 passed |
| `dotnet test RainbowGradient.slnx` | 13 passed (render headless de Overview, Treino e Visão sem erro de binding) |
| `ruff check` / `ruff format --check` | limpos |
| Ponte com core real (BSNES, ROM do dono sha1 `47e103d8…163b`) | `repeat=4` avança 4 frames; tempo real a ~60 fps (RTT 16 ms) |
| Controle real | P1 navega os menus até o Time Trial; comandos no P2 não movem o kart do P1 (teste real) |
| Determinismo | duas rodadas do mesmo savestate: 0 de 8.192 bytes de WRAM diferentes |
| Mapa de RAM | checkpoint `0x10C0` (achado por varredura), volta `0x10C1` (Data Crystal), chão `0x10AE` e velocidade `0x10EA` verificados; volta completa provada (127 → 128 → 129 → 130); fim de corrida pendente (PEND-007) |
| Baselines (800%, ~108 passos/s) | só acelera: 3 checkpoints (bate na 1ª curva); aleatória: mediana 0 |
| PPO, 1º treino (19 min, 127.976 passos, 505 episódios, GPU) | média de checkpoints por quinto do treino: 0,1 → 1,5 → 5,1 → 8,6 → 9,8; máximo 24 de 30 |
| Avaliação determinística do modelo | 9 checkpoints (3× a melhor baseline); 3 episódios idênticos = uma medida, não três amostras |
| Treino iniciado pelo app (continuação) | tela Treino ao vivo com 135.629 passos, ~111 passos/s, melhor episódio 25 de 30 |
| Worker "Assistir a IA" | 60 frames com decisão, ação mais provável escolhida, saída limpa, EmuHawk fechado |
| Rival (campeão) | v4: termina as 5 voltas em 80,5 s com 8,7% dos passos na areia (mediana de 3 corridas); v3 fazia 77,7 s com 15% |
| Corrida contra o Rival (`smk play`) | Match Race 2P real: P1 livre para o humano, IA no P2 vendo só a metade de baixo, a 100% e sem savestate depois da largada |

## Por seção da spec (adaptada ao SNES)

| Seção | Requisito | Estado | Evidência / próximo passo |
|---|---|---|---|
| 4 | Contratos, IPC versionado, loopback, ids correlacionados | PASS | `test_protocol.py`, `test_link.py`, ponte real |
| 5 | Emulador real, captura, comandos, reset por savestate, determinismo | PASS real (SNES) | testes `test_emulator.py`, dumps |
| 5.7 | P1 humano e P2 IA simultâneos | PASS real | Match Race 2P (`smk play`, botão "Correr contra o Rival"); P2 ligado no core BSNES (`RightPort`); viewports medidas: P1 metade de cima, P2 metade de baixo |
| 5.8 | Queda da conexão, input neutro, encerramento | PASS | Job Object; watchdog do Lua; parada por arquivo |
| 6 | Percepção só da visão do piloto | PASS | crop metade de cima medido no frame real; mapa de baixo fica fora |
| 6 | Ver o que a rede vê | Validado no app | telas Treino e Visão |
| 7 | Ações reais do SNES (◀/▶ × acelera/solta/freia; pulo e item opcionais) | PASS | `test_smk.py`, controle real |
| 8 | Recompensa auditável por termo, sem sinal privilegiado na observação | PASS real | progresso, checkpoint, volta, tempo, contramão, parado e fora da pista (areia, −0,30 por passo; ajustável com `smk train --offroad-penalty`; o valor de cada treino fica no `meta.json`) |
| 8 | Progresso na areia não pago (`offroad_progress=0`) | PASS (unidade) / em treino | a policy cortava em linha reta pela areia entre os checkpoints 18 e 22 (trajeto pela posição X/Y da RAM): mesmo progresso, caminho mais curto, só ~65% da velocidade; agora o avanço feito na areia é consumido sem pagar progresso nem checkpoint |
| 8 | Currículo de largadas | PASS real | `smk curriculum` salva estados na volta 1 no asfalto (cp 15/16/17, antes da curva em U onde a policy cortava pela areia); treino sorteia GO 2× + esses; avaliação, baselines e "Assistir" largam só do GO; voltas de largada no meio da pista contadas pelo contador do jogo (`before_start`) |
| 8 | Chão da pista (`0x10AE`) | PASS real | 64 asfalto, 84 areia, verificado com capturas e `test_real_smk_surface_reads_road_then_sand`; só 84 é punido |
| 9 | Demonstrações e Behavior Cloning | PASS sintético | falta gravar demonstrações suas no SMK |
| 10 | PPO real com retomada | PASS real | 1º treino + continuação pelo app |
| 11 | Neuroevolução | PASS (Acrobot) | não rodada no SMK ainda |
| 12 | Rivais persistentes, champion/challenger | PASS real | `training/champion.py`: o fim do treino e cada checkpoint correm 3 vezes contra o campeão; promove só quem é melhor (tempo de corrida + 0,5 × % de areia); versões anteriores guardadas |
| 13 | Paralelo, limites de recurso | NOT STARTED | uma instância a ~110 passos/s hoje |
| 14 | Desktop: Overview, Treino, Visão | Validado no app | demais telas PEND-006 |
| 15 | Baselines e avaliação reprodutível | PASS | `smk baseline`, `smk eval`, relatórios em `<dados>/reports` |
| 16 | CLI | PASS | pacote `cli/`: `doctor`, `config`, `game validate`, `bridge smoke`, `capture/controller test`, `preview`, `smk prepare/baseline/train/eval/curriculum/promote/champion/watch/play` |

## Próximo passo

1. Ver o valor de fim de corrida na RAM (PEND-007).
2. Gravar demonstrações suas no SMK → BC → PPO a partir do BC, comparado ao PPO puro.
3. Treinar o Rival no Match Race (hoje ele só treina no Time Trial e é avaliado contra o relógio).
