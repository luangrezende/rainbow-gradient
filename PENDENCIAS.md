# Pendências

## Abertas

### PEND-001 — Integração real com o MK64 bloqueada: falta ROM N64 legal
- Prioridade: P4 (fora do foco: o dono quer só jogos de SNES por enquanto)
- Categoria: geral
- Data: 2026-11-30
- Local: src/rainbow_gradient/bridge, tests/test_emulator.py
- Problema: BizHawk 2.11.1 instalado e ponte provada com core real usando a ROM SNES "Super Mario Kart (USA)" do dono (frameadvance, captura, tempo real). Falta uma ROM de **Mario Kart 64** (N64) do próprio cartucho para o adaptador MK64, a captura da pista, os comandos no kart e o treino.
- Impacto: captura do jogo, comandos no kart, reset, VS P1/P2 e todo treino real seguem BLOCKED
- Evidência: rainbow-gradient doctor (rom BLOCKED); test_emulator SKIP
- Solução sugerida: dump legal do cartucho (ex.: Retrode 2 com adaptador N64 ou similar) → `rainbow-gradient config set --rom <arquivo.z64>` → `game validate` → `capture test` → `controller test --player 1`
- Origem: sessão inicial neural-rival

### PEND-003 — Mapa de RAM de progresso do MK64 não verificado
- Prioridade: P4 (fora do foco: só SNES por enquanto)
- Categoria: geral
- Data: 2026-11-30
- Local: configs/memory-maps/mk64-progress.toml
- Problema: RewardOracle sem fonte de progresso real; RL fica BLOCKED; nenhum endereço foi inventado
- Impacto: não avaliado
- Evidência: MemoryMap.load recusa verified=false
- Solução sugerida: Com ROM e BizHawk, achar lap_progress/lap/finished pela RAM Search, provar em 3 voltas e 2 savestates, registrar procedência e sha1_z64
- Origem: sessão inicial neural-rival

### PEND-004 — EmuHawk pode travar se o socket fechar sem QUIT
- Prioridade: P2
- Categoria: geral
- Data: 2026-11-30
- Local: src/lua/bridge.lua, bridge/link.py
- Problema: ReceiveString do BizHawk 2.11 não trata recv==0 no prefixo de tamanho; queda do Python pode prender o EmuHawk num laço (risco no VS com humano)
- Impacto: não avaliado
- Evidência: SocketServer.cs (tag 2.11) ReceiveString
- Solução sugerida: No spike, matar o Python no meio da corrida e medir; se travar, trocar comando por caixa de correio em memória nomeada (não bloqueante)
- Origem: sessão inicial neural-rival

### PEND-009 — Treino cai quando um controle USB desconecta
- Prioridade: P2
- Categoria: geral
- Data: 2026-11-30
- Local: src/rainbow_gradient/bridge/launcher.py (config do EmuHawk), cli/smk.py (cmd_train)
- Problema: o treino 20261130-192432 morreu aos 7,7 min com `ConnectionResetError`; a última linha do log do EmuHawk é "Disconnecting SDL gamepad ... SimRuito Pedals" e o processo sumiu. O treino não se recupera: salva o modelo, mas não reabre o EmuHawk nem promove
- Impacto: treino longo perdido sem aviso quando um dispositivo USB cai
- Evidência: `%LOCALAPPDATA%\RainbowGradient\runs\smk-ppo-20261130-192432\report.json` (campo error) e `emuhawk\emuhawk.log`
- Solução sugerida: confirmar no código do BizHawk 2.11 se dá para desligar a entrada SDL no config da instância de treino (ela não precisa de controle físico); senão, reabrir o EmuHawk e continuar o `learn` do ponto salvo. Aceite: desconectar a pedaleira no meio do treino e o treino seguir
- Origem: limpeza para o GitHub

### PEND-005 — Alinhamento frame/input do OBSERVE não validado
- Prioridade: P3
- Categoria: geral
- Data: 2026-11-30
- Local: src/lua/bridge.lua handlers.OBSERVE
- Problema: Não se sabe se joypad.get após frameadvance devolve o input do frame mostrado no screenshot anterior
- Impacto: não avaliado
- Evidência: hipótese documentada em docs/BIZHAWK.md
- Solução sugerida: Gravar padrão conhecido (A a cada 10 frames) e conferir deslocamento; ajustar ordem no Lua
- Origem: sessão inicial neural-rival

### PEND-006 — Fases 4 a 9 da spec dependem do jogo real
- Prioridade: P3
- Categoria: geral
- Data: 2026-11-30
- Local: docs/IMPLEMENTATION-STATUS.md
- Problema: PPO treina no Super Mario Kart real, há Rival persistente (champion/challenger) e corrida contra ele no Match Race; o desktop tem Overview, Treino e Visão. Falta: híbrido BC+RL com demonstrações reais, treino paralelo, ONNX e as demais telas (Games, Demonstrations, Training Lab, Rivals, Experiments, Resources, Settings)
- Impacto: não avaliado
- Evidência: IMPLEMENTATION-STATUS.md
- Solução sugerida: Seguir a ordem da seção 18 depois de fechar a integração real
- Origem: sessão inicial neural-rival

### PEND-007 — Mapa de RAM do SMK: observar o valor de fim de corrida
- Prioridade: P3
- Categoria: geral
- Data: 2026-11-30
- Local: configs/memory-maps/smk-mario-circuit-1.toml
- Problema: Voltas completas já provadas no jogo (contador 127->128->129->130 com checkpoint 0..29, modelo de 227.090 passos). Falta ver o valor de fim de corrida (133 documentado) para usar `finished_lap_value`; hoje o fim vem da contagem de 5 voltas do oráculo
- Impacto: baixo (o oráculo já termina a corrida ao fechar 5 voltas)
- Evidência: provenance do mapa; episódios "finished" no treino
- Solução sugerida: rodar um modelo que termine as 5 voltas lendo 0x10C1 até o fim; confirmar 133 e ligar finished_lap_value
- Origem: SMK primeiro jogo

### PEND-010 — Microsoft.NET.Test.Sdk: major disponível (17.14.1 → 18.12.0)
- Prioridade: P3
- Categoria: Dependencies
- Data: 2026-12-01
- Local: tests/desktop/RainbowGradient.Desktop.Tests/RainbowGradient.Desktop.Tests.csproj
- Problema: dotnet list package --outdated: Microsoft.NET.Test.Sdk 17.14.1 → 18.12.0
- Impacto: não avaliado
- Evidência: dotnet list package --outdated: Microsoft.NET.Test.Sdk 17.14.1 → 18.12.0
- Solução sugerida: analisar breaking changes antes de atualizar
- Origem: auditoria deep 45

### PEND-011 — xunit.runner.visualstudio: major disponível (3.1.4 → 4.0.1)
- Prioridade: P3
- Categoria: Dependencies
- Data: 2026-12-01
- Local: tests/desktop/RainbowGradient.Desktop.Tests/RainbowGradient.Desktop.Tests.csproj
- Problema: dotnet list package --outdated: xunit.runner.visualstudio 3.1.4 → 4.0.1
- Impacto: não avaliado
- Evidência: dotnet list package --outdated: xunit.runner.visualstudio 3.1.4 → 4.0.1
- Solução sugerida: analisar breaking changes antes de atualizar
- Origem: auditoria deep 45

## Resolvidas

### PEND-008 — SMK: calibrar viewports do VS 2 jogadores
- Prioridade: P3
- Categoria: geral
- Data: 2026-11-30
- Local: src/rainbow_gradient/games/smk/adapter.py
- Problema: Time Trial usa a metade de cima (medida); no VS a tela divide P1/P2 e as viewports não foram medidas
- Impacto: não avaliado
- Evidência: SuperMarioKart.viewport(VERSUS) levanta erro sem calibração
- Solução sugerida: Entrar no Match Race 2P, capturar frames e medir as duas regiões; teste que o crop do P2 não tem pixel do P1
- Origem: SMK primeiro jogo
- Resolvido: 2026-11-30 — Match Race 2P medido no frame real (P1 metade de cima, P2 metade de baixo, `VERSUS_VIEWPORTS`); `smk play` com a IA no P2

### PEND-002 — PyTorch CUDA e Stable-Baselines3 não instalados
- Prioridade: P2
- Categoria: geral
- Data: 2026-11-30
- Local: pyproject.toml extra ml
- Problema: Imitação (BC) e PPO não implementados nem testados: download de ~2,5 GB pede autorização
- Impacto: não avaliado
- Evidência: torch 2.14.1+cu130 (CUDA 13.0, RTX 4090) e SB3/sb3-contrib 2.9.2 no extra ml; BC e PPO implementados; pytest 64 passed incl. passo BC em CUDA
- Solução sugerida: Após AUTORIZO, uv add torch (índice cu12x) stable-baselines3 sb3-contrib; implementar BC e PPO com smoke test
- Origem: sessão inicial neural-rival
- Resolvido: 2026-11-30
