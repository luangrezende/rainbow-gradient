# Pendências

## Abertas

### PEND-040 — SMW: o primeiro treino aprendeu a esperar o tempo acabar
- Prioridade: P2
- Categoria: treino
- Data: 2026-12-04
- Local: configs/games/super-mario-world.json (rewards); %LOCALAPPDATA%/SnesGym/runs/smw-yi1-zero
- Problema: 860 mil passos, 3.494 tentativas, nenhuma chegada. Até a tentativa ~1.744 a mediana era ~390 px e o máximo 3.513 px; depois o desfecho "tempo esgotado" passou a dominar (316 de 436 num bloco) e a mediana caiu para ~290 px, antes do primeiro Koopa. Esperar custa "Parado" −0,1 por passo depois de 50 mais o fim por tempo −30 (≈ −50), perto da morte (−60), e o avanço até o Koopa paga pouco (~0,1 × 90 px).
- Impacto: a IA não passa da YI1 e a live mostra o Mario parado
- Evidência: episodes.jsonl do smw-yi1-zero (blocos de 436 tentativas: timeout 0 → 3 → 0 → 5 → 50 → 316 → 291 → 282); promotion.jsonl: candidatos de 700–850 mil passos com 291–308 px; Rival v3 (150 mil passos) 403 px
- Solução sugerida: aplicar a regra "esconder ≈ morrer < avançar" do DKC: pagar a chegada até o Koopa e o pulo sobre ele (avanço mais alto no começo ou marco a cada 100 px), sem castigar mais o tempo esgotado; largadas no meio da fase (`checkpoint_every`) para o começo não ser a única prática. Treinar do zero com a config nova
- Como fechar: treino novo em que "tempo esgotado" fica abaixo de 10% das tentativas e a mediana passa de 1.000 px; aceite final: Rival termina a YI1
- Origem: sessão snes-gym 03/12

### PEND-041 — SMW: campanha YI2 → YI3 → YI4
- Prioridade: P3
- Categoria: funcionalidade
- Data: 2026-12-04
- Local: configs/games/super-mario-world.json (campaign); %LOCALAPPDATA%/SnesGym/games/smw/states
- Problema: para a live passar fase a fase falta a campanha. Feito: largadas `smw-yi2.State` (level 42) e `smw-yi3.State` (level 39, gravada pelo caminho do mapa a partir da chegada da YI2), as duas carregam e andam; a chegada da YI2 dá `goal` 251 em x ~4827. Da YI1 o mapa leva à Yellow Switch Palace (fora da rota), por isso a campanha começa na YI2.
- Impacto: live e treino ficam presos à fase única
- Evidência: notes do preset; tools/route.py carregando smw-yi3.State (level 39, x 16 → 307 correndo)
- Solução sugerida: `campaign.levels` YI2, YI3, YI4 com `between` [nada 300 passos, B 1 passo, nada 50 passos] (1.200 quadros até o mapa parar na fase seguinte, conferido de YI2 para YI3); `tools/goal_search.py` na YI3 para conferir a chegada e gravar a largada da YI4 pelo mesmo caminho; `enter_check` Right para descartar entrada parada
- Como fechar: live entra sozinha da YI2 na YI3 depois de uma chegada; aceite: `campaign.jsonl` com `next_level` e a largada da YI4 gravada
- Origem: sessão snes-gym 03/12

### PEND-036 — Treino às vezes nasce na velocidade normal (174 passos/s em vez de ~440)
- Prioridade: P2
- Categoria: desempenho
- Data: 2026-12-03
- Local: src/snes_gym/session.py (set_speed na abertura), src/lua/bridge.lua (SPEED)
- Problema: o run aovivo-20261203-1504-arquivo2 ficou do começo ao fim em 173-176 passos/s (≈ 12 emuladores × 60 quadros/s ÷ 4, tempo real), com EmuHawk e treinador quase sem CPU e GPU em 3%; game.json pede 3200%. Reiniciar resolveu (arquivo3: 449). Causa não achada.
- Impacto: treino 2,5x mais lento sem aviso
- Evidência: updates.jsonl do arquivo2 (174 constante) x atras (440) e arquivo3 (449); descartados: arquivo de células (desligado 2 min, seguiu 174), página de treino (parada 1 min, seguiu 174), emulador sozinho com a mesma largada (bench_vec 147 passos/s); emulators.jsonl sem reinício de emulador
- Origem: sessão snes-gym 03/12 (dono perguntou se estava em 800%)
- Como fechar: telemetria compara passos/s com o esperado e o treino reaplica `set_speed` (ou avisa) quando cai perto do tempo real; aceite: reproduzir (ou provar que a velocidade reaplicada volta) com o treino real

### PEND-037 — DKC: treino parado pelo dono com o Coral ainda travado e a Jungle do fim caindo
- Prioridade: P2
- Categoria: treino
- Data: 2026-12-03
- Local: %LOCALAPPDATA%/SnesGym/runs/dkc-aovivo-20261203-1541-arquivo3 (model.zip 16:17), configs/games/donkey-kong-country.json
- Problema: o dono parou tudo às 16:18 ("depois vemos isso"). O Coral segue preso em x 1792 depois de ~70 mil tentativas: o arquivo de células saturou em 44 células sem nenhuma novidade, e as mortes do canto de cima são a lula roxa (Squidge) num beco encostado na parede (scratchpad canto/*.png). A Jungle perto do fim caiu de 24/24 (15:53) para 0/31 (16:15) e "perdeu Kong" subiu de 5% para 19%, sem causa achada (o corte de subida da R95 foi revertido na R97).
- Impacto: a IA não passa da fase 4 e pode estar esquecendo o fim da Jungle
- Evidência: ajustes.log R89–R98 no scratchpad da sessão; episodes.jsonl do arquivo3
- Origem: sessão snes-gym 03/12
- Como fechar: retomar do model.zip do arquivo3 com o dono escolhendo o próximo passo para o Coral; antes, medir a Jungle do fim (largada jungle-hijinx-fim) com o modelo de 15:53 e o de 16:17 e ver se a queda é da rede ou da amostra; aceite: Jungle do fim de volta a ~60%+

### PEND-020 — DKC: outras salas bônus e outros animais
- Prioridade: P3
- Categoria: funcionalidade
- Data: 2026-12-02
- Local: configs/games/donkey-kong-country.json
- Problema: O dono quer bônus por explorar a fase e pegar tudo. Feito: letras K/O/N/G e palavra KONG completa (0x057F, verificadas), Rambi com o DK (`animal` 0x0E67; o 0x12B7 era falso positivo na Ropey) e a sala bônus que o Rambi abre (`bonus` 0x0032). Falta: conferir `bonus` nas outras salas bônus e `animal` com o Diddy montado e com Enguarde/Winky/Expresso. Altura do Kong feita em 02/12 (`y` 0x1AF3, prêmio record "Subida").
- Impacto: outra sala bônus ou outro animal pode usar outro byte e não pagar (falso negativo; não paga errado)
- Evidência: scratchpad dk_jump.py/dkjump (K no passo 107), dk_reward_check2.py; dk_tour.py: letra O no ar no passo 282, não coletada. 03/12: o dono viu a live pegar o Enguarde na Coral (caixote no fundo do poço) e `animal` não pagou em 504 tentativas do treino nem em 300 da live; candidatos 0x0E65/0x0E69/0x0E6B (slot 0/2/3 da mesma tabela) ficaram 0 em 58 tentativas da política em emulador à parte e em 2731 amostras do emulador 1 do treino, porque nenhuma montou o Enguarde
- Solução sugerida: Largadas antes de cada sala bônus e de cada animal das fases da campanha, diff da WRAM nesses passos; aceite: GameEnv paga nos passos certos e 0 nas fases sem o evento
- Origem: sessão snes-gym 02/12
- Como fechar: savestate com o Diddy ou o DK montado no Enguarde (gravar na live quando acontecer, ou roteiro de botões a partir de uma largada do poço só para conferir) e ler 0x0E65..0x0E6B; aceite: um byte muda ao montar e volta ao desmontar, conferido no quadro
- Andamento (02/12 20h10): nos 3 últimos treinos `bonus` pagou só na Jungle Hijinx (33×) e `animal` nenhuma vez fora dela; Pega Kong pagou 4× na Coral (barril do DK, sinal 0x0579). As outras salas e animais ficam em fases que a IA ainda não alcança ou não explora; conferir quando aparecerem no episodes.jsonl (termo zerado onde o quadro mostra o evento)

### PEND-023 — DKC: conferir largadas e fim das fases 3 e 4 da campanha
- Prioridade: P3
- Categoria: funcionalidade
- Data: 2026-12-02
- Local: configs/games/donkey-kong-country.json (campaign), states/dkc-reptile-rumble.State
- Problema: A largada da Reptile Rumble e da Coral Capers é gravada sozinha quando um emulador termina a fase anterior (record_next_level). Duas gravações falsas já aconteceram (fim falso ao entrar pelo mapa; corrigido no reward.py). O fim por cleared >= 16 só foi conferido na Jungle Hijinx; Coral Capers é na água (Enguarde) e pode marcar diferente.
- Impacto: Largada errada faz o treino praticar a fase errada; fim que não dispara deixa a IA presa na fase
- Evidência: scratchpad look/reptile-falso.State e look2/reptile-falso2.State (eram a Ropey, x 6161/6168); campaign.jsonl do run registra next_level
- Solução sugerida: Quando campaign.jsonl mostrar next_level para a Reptile/Coral, abrir o quadro do state (dk_look.py) e conferir que é a fase certa; na primeira vitória de cada fase, conferir cleared >= 16 no quadro da placa EXIT. Aceite: quadro da fase certa e fim só na saída
- Origem: sessão snes-gym 02/12
- Estado 2026-12-02 19h: largadas da Reptile Rumble (17:07) e da Coral Capers (17:16) conferidas pelo quadro; a falsa da Reptile está renomeada como inválida. Falta só o fim da Coral (cleared >= 16 na primeira vitória dela, quadro da placa) e a largada da Barrel Cannon Canyon que essa vitória grava.
- Estado 2026-12-02 22h: o topo do poço da Coral (x 1770, y 9729) não é a saída: cleared vai 1→9 (bit 3 = morte) com as vidas intactas e o jogo volta ao mapa no nó da Coral; uma regra de fim por bit 3 virou fim falso e foi revertida em 3 min, sem largada falsa gravada. Do mapa depois da Coral, o `between` (espera, B) entra de novo na Coral e o `enter_check` aprovaria (anda 304): a fase 5 precisa de `levels[4].enter` com o caminho no mapa (Direita/Cima/Baixo não andam ali; Esquerda vai à Reptile), só descobrível com a primeira vitória real. Evidência: scratchpad dk_top.py, dk_next.py, dk_mapdir2.py, next-look/mapa-apos-coral.State; explorador go-explore (explore-coral, explore-top) sem cleared >= 16. Reconferido: depois do evento do topo e depois de uma morte por inimigo o mapa fica igual (nenhuma direção abre caminho novo; Esquerda vai à Reptile nos dois), então o topo não é a saída. Explorador saindo das células do topo (885 rodadas, 158 células) ficou em x 0–1792, y 9682–10785 sem cleared >= 16: a saída não está ao alcance de ações aleatórias, fica para a IA achar. As mortes que a prendiam no topo eram de um inimigo roxo que sumia na percepção cinza; o DKC passou para cor (scratchpad death-obs/ep0.png mostra o cinza). Trava feita: o record_next_level descarta (`"result": "same_level"`) a entrada que larga no mesmo progresso do começo da fase que acabou (no emulador, a reentrada cai em x 0, y 10729, igual à largada da Coral; as outras largam em 84, 5954 e 266); vale a partir do próximo treino iniciado. Fechar: na primeira vitória da Coral (cleared >= 16 no campaign.jsonl), conferir o quadro da placa e gravar o `enter` da Barrel Cannon Canyon pelo mapa antes de deixar o record_next_level gravar.

### PEND-033 — OBS: processo antigo do navegador ainda prende 14 GB depois da correção do vazamento do overlay
- Prioridade: P3
- Categoria: operação
- Data: 2026-12-02
- Local: OBS (obs-browser-page), src/snes_gym/live/overlay.html
- Problema: O overlay vazava memória (data URL nova por quadro em "o que ela vê" e na atenção, presa no cache de imagens do Chromium; +1,6 MB/s, 4,5 GB de working set após ~6 h de live) e a live travava com queda de fps. Corrigido com `createImageBitmap(Blob)`; a fonte "Overlay da live" foi recarregada e o processo novo dela fica em ~110 MB. O renderer antigo (PID 39068 nesta sessão do OBS) parou de crescer, mas não devolve os 14,4 GB privados; recarregar "Tela de pausa" e "Tela de início" não o fechou.
- Impacto: RAM livre ~5 GB enquanto o OBS estiver aberto; não cresce, mas a falta de RAM soma à queda de fps (03/12: 14,1 GB ainda presos, dono escolheu não reiniciar o OBS durante a live)
- Evidência: Playwright no overlay: heap JS 1,2 MB estável; renderer +2,5 MB/s com e sem /video e /treino, estável (~120 MB) só sem as data URLs; depois da correção 93→118 MB em 70 s; obs-browser-page 28204 em 110 MB
- Solução sugerida: Fechar e abrir o OBS no fim da live (escolha do dono); aceite: nenhum obs-browser-page acima de 1 GB
- Origem: sessão snes-gym 02/12

### PEND-034 — Treino: emuladores ociosos no passo sincronizado (mais emuladores quase não rendem)
- Prioridade: P3
- Categoria: performance
- Data: 2026-12-02
- Local: src/snes_gym/training/vec.py (ThreadedVecEnv), src/lua/bridge.lua (STEP)
- Problema: Com 8 emuladores cada thread de ambiente passa ~50% esperando o EmuHawk (4 quadros + `comm.mmfScreenshot`) e ~37% parada esperando a thread principal (inferência e buffer); Python (PNG, recorte, regras) ~6% e PPO ~7%. Cada passo espera o emulador mais lento. De 8 para 10 emuladores: 336 → ~360 passos/s (+7%), CPU 69 → 80%, RAM livre 6,5 → 4,7 GB.
- Impacto: Velocidade do treino presa em ~2,8× por emulador; `speed_percent` (800) não é o limite
- Evidência: py-spy 40 s no PID do treino (scratchpad train-prof.txt, prof_sum.py); updates.jsonl dos runs aovivo-20261202-2207-inimigo (8192 passos/24,4 s) e aovivo-20261202-2304-10emu (10240/28,5 s)
- Solução sugerida: Passo em dois grupos alternados (enquanto a rede decide um grupo, o outro emula) ou sem esperar o mais lento; medir passos/s no mesmo run antes × depois; aceite: +25% passos/s sem perder episódios nem mudar a recompensa
- Origem: sessão snes-gym 02/12
- Medido em 03/12 (treino de 12 emuladores rodando junto, números com essa carga): 8 → 12 emuladores 500 → ~540 passos/s (+7%); sem PPO, 8 em threads 469 e 8 em processos (SubprocVecEnv) 518 (+10%): o GIL não é o gargalo e um processo por emulador não paga. Um emulador sozinho: 7,7 ms/passo (STEP 6,0 ms, dos quais o PNG do `comm.mmfScreenshot` 1,5 ms; RAM 0,4 ms; Python ~1,3 ms); a espera pelo mais lento sozinha preveria ~800 (8) e ~1.150 (12) passos/s. Fase de atualização do PPO: 2,0 s de 12,3 s por ciclo com batch 128, 1,2 s com batch 512 (~+7% se trocar). O núcleo já é o Snes9x (`snes9x.wbx` no emuhawk.log), não o BSNES. Scripts: scratchpad bench_vec.py, bench_subproc.py, step_spread.py, bench_update.py, png_cost.py. Dois grupos alternados (PPO com `collect_rollouts` próprio, testado com emulador falso) medidos contra o PPO normal, 8 emuladores reais e mesmo modelo, alternando: 400/386 → 415/419 passos/s (+4 a 8%), abaixo do aceite de +25%; código retirado (bench_pipe.py no scratchpad). O teto agora é o emulador (STEP 6 ms, PNG 1,5 ms) e a disputa de CPU entre emuladores

### PEND-035 — docs/BIZHAWK.md diz núcleo BSNES, mas o treino de 1 jogador roda no Snes9x
- Prioridade: P4
- Categoria: documentação
- Data: 2026-12-03
- Local: docs/BIZHAWK.md (linha 4), src/snes_gym/bridge/launcher.py (`BSNES_CORE`, `RightPort` no 2P)
- Problema: O `emuhawk.ini` das instâncias tem `PreferredCores.SNES = Snes9x` e o log do treino carrega `snes9x.wbx`; a doc e o ajuste de porta 2 (`RightPort` do BSNES) supõem BSNES
- Impacto: Fato errado na doc; o 2P pode estar com a porta 2 configurada no núcleo que não é usado
- Evidência: runs/dkc-aovivo-20261203-0903-doze/emuhawk/emuhawk.log ("Mouting `snes9x.wbx`"); %LOCALAPPDATA%/SnesGym/emu/emuhawk.ini
- Solução sugerida: Conferir no código-fonte da tag 2.11.1 o núcleo padrão e qual ini o 2P usa; corrigir a doc e, se o 2P também roda Snes9x, o ajuste da porta 2; aceite: doc e log do 1P e do 2P dizendo o mesmo núcleo
- Origem: sessão snes-gym 03/12

## Resolvidas

### PEND-032 — DKC: pena por ficar perto de inimigo e por encostar no coral (teto/chão)
- Prioridade: P2
- Categoria: funcionalidade
- Data: 2026-12-02
- Local: configs/games/donkey-kong-country.json (signals, rewards)
- Problema: O dono pediu pena por ficar perto de inimigo e por ficar colado no coral lá em cima. A pena "Encostado" (x == x_prev e vx != 0) só pega parede lateral: no topo da Coral disparou em 3% dos passos, porque debaixo d'água ela desliza no coral (teto/chão) e o x muda. Sem endereço verificado não entra sinal (regra do projeto).
- Impacto: Sem esses sinais a IA só sente o inimigo pela morte (−100) e por perder o Kong (−70), e o coral só pela parede lateral
- Evidência: scratchpad dk_movers.py/dk_ytable.py: tabela de 4 objetos com x em WRAM 0x0B1D–0x0B23 (u16le, valores se movem sozinhos; um fora da tela), sem tabela de y paralela achada; dk_vy.py: 0x0F91 dá +512/−512/0 com Cima/Baixo/nada, parece o direcional e não a velocidade (o y não acompanhou)
- Solução sugerida: Achar a tabela de objetos do DKC (x e y por slot) mudando o estado com o inimigo roxo à vista e cruzando posição na tela com a câmera; achar velocidade vertical (ou byte de colisão do Kong) comparando nadar livre × empurrar teto/chão de coral. Aceite: sinal conferido em 2 situações e quadro; recompensa `step` com distância ao inimigo mais perto e "Encostado" com teto/chão; pior caso parado+encostado abaixo da morte
- Origem: sessão snes-gym 02/12
- Resolvida 2026-12-02 22h10: tabelas de objetos x 0x0B19+2n, y 0x0BC1+2n, tipo 0x0D45+2n (slot 1 DK, 2 Diddy) conferidas no quadro; inimigos por tipo (5, 6, 41, 47, 77, 85, 87) pelo objeto mais perto no passo antes da faísca (tipo 23) em 120 tentativas, com quadros. Termo `enemy_near` (step com value, até 64 px, −0,25) e `wall` por botão segurado sem mudar o x dos Kongs (100% dos passos presos no coral; teto e chão ficaram de fora porque Cima/Baixo/B não andam em terra). Motor: `pressed_<Botão>` nas expressões e `step` com `value`. Treino aovivo-…-inimigo: os dois termos em 40/40 tentativas.

### PEND-013 — Treinos antigos do Rainbow Gradient não migrados
- Prioridade: P4
- Categoria: geral
- Data: 2026-12-02
- Local: `%LOCALAPPDATA%\RainbowGradient` (runs, reports) → `%LOCALAPPDATA%\SnesGym`
- Problema: a migração copiou settings, configs do EmuHawk, o jogo SMK, largadas e Rivais; os runs antigos ficaram (telemetria v1, que o app novo não lê). A pasta antiga segue intacta e o `emuhawk_path` ainda aponta para o BizHawk dentro dela
- Impacto: curvas dos treinos antigos não aparecem no app; apagar a pasta antiga quebraria o EmuHawk configurado
- Evidência: BizHawk em %LOCALAPPDATA%\SnesGym\emu (SHA-1 igual, doctor ok, treino aovivo-20261202-2017-o e live rodando dele); Rivais e largadas conferidos byte a byte; pasta RainbowGradient apagada com AUTORIZO A-515942 e A-63EC93 (ls: nao existe)
- Solução sugerida: mover o BizHawk para `%LOCALAPPDATA%\SnesGym\emu`, `snes-gym config set --emuhawk` no novo caminho e decidir se a pasta antiga pode ser apagada (dado real: pede autorização)
- Origem: snes-gym (migração)
- Resolvido: 2026-12-02
- Andamento (02/12): dono escolheu fazer depois da live (treino e live no ar usam a máquina; BizHawk com a pasta travada pelos EmuHawk abertos)
- Andamento (02/12 20h10): BizHawk copiado para `%LOCALAPPDATA%\SnesGym\emu\BizHawk-2.11.1` (diff -rq vazio, SHA-1 do EmuHawk.exe igual) e `emuhawk_path` reapontado (`snes-gym doctor` ok; EmuHawk aberto do caminho novo carregou a ROM conferida pelo SHA-1). Treino e live abertos seguem no exe antigo até reabrir. Falta só a decisão do dono: apagar `%LOCALAPPDATA%\RainbowGradient` (runs v1 antigos, 109 MB, que o app não lê; dado real, pede AUTORIZO) ou manter
- Andamento (02/12 20h20): dono escolheu apagar. Rivais e largadas conferidos byte a byte nas cópias do SnesGym (champion.json difere: formato novo); treino reaberto (aovivo-…-o) e live já rodam do BizHawk novo, nada usa a pasta antiga. Falta só o AUTORIZO literal pedido pelo guard para `rm -rf` da pasta
- Andamento (02/12 20h21): com AUTORIZO A-515942 saíram instances, reports, rivals, runs, states e settings.json. Resta `RainbowGradient\emu` (cópia antiga do BizHawk, 155 MB, sem uso): a remoção dela é outro pedido do guard (A-63EC93)

### PEND-025 — Live: supervisor que reabre o worker sem pausa
- Prioridade: P2
- Categoria: geral
- Data: 2026-12-02
- Local: snes-gym live (worker) e run.cmd/ferramenta de live
- Problema: Se o worker da live cair ou precisar de código novo, a tela fica parada até alguém reabrir; reinício manual vira pausa visível (02/12 três pausas).
- Impacto: não avaliado
- Evidência: restart no ar 20h16: servidor caiu em 0,35 s e tela de volta (video + passo) em 6,03 s, antes ~10 s; tela voltou sozinha sem trocar de cena (cena Ao vivo, captura conferida); dono aceitou ~6 s com o aviso na tela; EmuHawk abre em paralelo com torch e modelo (cli/workers.py), worker que cai depois de rodar reabre sem espera (session.py); 201 passed
- Solução sugerida: Script de sessão de live que reabre o worker sozinho ao sair (com stdin aberto), e overlay que mantém o último quadro enquanto reconecta; aceite: matar o worker e a tela voltar sozinha em < 5 s sem trocar de cena
- Origem: preexistente
- Resolvido: 2026-12-02
- Andamento (02/12): `snes-gym live-session` implementado (`src/snes_gym/cli/session.py`, `tests/test_session.py` 5 testes, suíte 163 passed); overlay reconecta o vídeo ao voltar e mostra "A IA está sendo atualizada…" no lugar da tela (conferido no preview). 02/12 19h06 a live no ar passou para o `live-session` (dono escolheu; Pausa, imagem conferida pela captura da fonte, Ao vivo com 0 quadro perdido). Falta medir a volta ao matar o worker (não feito com a transmissão no ar); o worker leva ~15 s para subir (EmuHawk + modelo), então o aceite de < 5 s não se cumpre só com o supervisor — cair para "tela de aviso sem trocar de cena" ou manter o EmuHawk vivo entre workers
- Andamento (02/12 19h36): primeiro reinício real pelo arquivo `restart` (dono escolheu): worker de volta em ~7 s, painel ao vivo, mas a tela do jogo ficou preta no OBS até recarregar a fonte. O religamento do `/video` no `events.onopen` saiu do overlay.html quando a sessão de UI regravou o arquivo; o <img> multipart não dispara onerror quando o servidor cai. Correção pedida à sessão de UI (personal-ecosystem-76), que está editando o arquivo: no onopen depois de perda, reabrir `/video?<ts>` e zerar `farmOn`. Aceite: `touch restart` e a tela voltar sozinha, sem recarregar a fonte
- Andamento (02/12 19h47): religamento de volta no overlay.html (`wasLost` no EventSource: ao reconectar reabre `/video?<ts>` e zera `farmOn`). Testado num servidor falso derrubado e reerguido: a página pediu /events, /video?ts e /treino?ts sozinha. Publicado no OBS com uma recarga da fonte (imagem conferida). Falta o aceite no ar: no próximo `restart` da live a tela voltar sem recarregar a fonte
- Andamento (02/12 19h56): reinício no ar pelo arquivo `restart` (dono escolheu): o worker voltou em ~10 s e a tela do jogo voltou sozinha, sem recarregar a fonte (captura `save_source_screenshot` conferida). Falta só o tempo: o aceite pede < 5 s e o worker leva ~10 s (EmuHawk + modelo); fechar exige manter o EmuHawk vivo entre workers ou o dono aceitar ~10 s com o aviso na tela
- Andamento (02/12 20h10): medido por fase (scratchpad live_startup_timing.py): import torch 1,9 s, modelo 1,9 s, EmuHawk 4,1 s, resto 0,9 s = 8,9 s em série. O worker agora abre o EmuHawk numa thread junto com o import do torch e a carga do modelo (`cli/workers.py`, `_discard` fecha o emulador se a live sair antes): 5,3 s e 5,5 s da largada do Python à primeira tela (live_startup_parallel.py, com o treino de 8 emuladores rodando). Worker que cai depois de rodar reabre sem a espera de 1 s (`session.py`, teste novo; suíte 201 passed). Falta: reabrir a live para o código novo valer e medir a volta pelo `restart` (~6 s esperados, contra o aceite de < 5 s)

### PEND-031 — DKC: progresso só em x não vê o poço vertical da Coral
- Prioridade: P2
- Categoria: geral
- Data: 2026-12-02
- Local: configs/games/donkey-kong-country.json (progress x) e campaign.checkpoint_every
- Problema: Depois de x 1792 a Coral Capers sobe na vertical (~700 px de y). O progresso mede só x: o % da live para em 28%, a melhor versão não sai de Fase 4 · 28% e nenhuma largada automática nasce dentro do poço (checkpoint por progresso), então toda tentativa refaz a subida antes de encarar a água-viva do topo
- Impacto: A IA treina pouco o obstáculo onde morre; a live mostra a IA parada em 28% mesmo subindo
- Evidência: live reaberta 20h16 (dono): overlay mostra Evolucao Fase 4 44% com a subida contando (antes travava em 28%); captura save_source_screenshot after-restart.png; treino 2003-n com tentativas da Coral ate 2838 (x 1792 + subida); largadas auto1792-up253/up750/up1004 no poco
- Solução sugerida: Largada no poço (checkpoint também por recorde de altura, ou progresso da fase que soma subida); aceite: largada automática dentro do poço e % da Coral passando de 28% quando ela sobe
- Origem: sessão
- Resolvido: 2026-12-02
- Andamento (02/12 19h35): largada no poço feita: `campaign.checkpoint_climb` ("climb") e `checkpoint_climb_every` 250 gravam largada por degrau de subida (`CheckpointRecorder`, 4 testes; suíte 188 passed). Treino aovivo-20261202-1933-l já gravou `dkc-coral-capers-auto1792-up253` (y 10065, meio do poço) e `auto1792-up750` (y 9855, ao lado do balão de vida do topo, conferido na imagem). Junto: termo `visit` (Exploração, célula 64 px perto da frente) paga descer e ir à esquerda depois do balão, que é o caminho (dono). Falta: o % da live e a melhor versão seguem em x, parados em 28% dentro do poço
- Andamento (02/12 20h05): progresso da Coral = x + subida (`env.py`, `CheckpointRecorder`, `phase_lengths`; 3 testes). No treino aovivo-20261202-2003-n as tentativas da Coral já passam de 1792 (máx 2838 nas últimas 800). Falta: reabrir a live para o % do overlay usar o código novo

### PEND-015 — README sem capturas da interface nova
- Prioridade: P4
- Categoria: docs
- Data: 2026-12-02
- Local: README.md, README.pt-BR.md, docs/images
- Problema: as capturas antigas mostravam telas que não existem mais e saíram; faltam capturas reais do app novo (Configurar com a prévia, Treino ao vivo)
- Impacto: README só em texto
- Evidência: docs/images/training.png e rewards.png: telas reais do app (MainWindow/EditorView com o dkc e o run aovivo-20261202-2003-n, render headless Skia pelos estilos reais); nos dois README; tabela de status do DKC atualizada
- Solução sugerida: capturar o app real com um treino do DKC rodando e com a prévia aberta; adicionar ao README
- Origem: snes-gym
- Resolvido: 2026-12-02

### PEND-011 — xunit.runner.visualstudio: major disponível (3.1.4 → 4.0.1)
- Prioridade: P3
- Categoria: Dependencies
- Data: 2026-12-01
- Local: tests/desktop/SnesGym.Desktop.Tests/SnesGym.Desktop.Tests.csproj
- Problema: dotnet list package --outdated: xunit.runner.visualstudio 3.1.4 → 4.0.1
- Impacto: não avaliado
- Evidência: 02/12 20h: xunit.runner.visualstudio 3.1.4 -> 4.0.1; dotnet test 27/27 passed
- Solução sugerida: analisar breaking changes antes de atualizar
- Origem: auditoria deep 45
- Resolvido: 2026-12-02
- Andamento (02/12): dono escolheu atualizar depois da live

### PEND-010 — Microsoft.NET.Test.Sdk: major disponível (17.14.1 → 18.12.0)
- Prioridade: P3
- Categoria: Dependencies
- Data: 2026-12-01
- Local: tests/desktop/SnesGym.Desktop.Tests/SnesGym.Desktop.Tests.csproj
- Problema: dotnet list package --outdated: Microsoft.NET.Test.Sdk 17.14.1 → 18.12.0
- Impacto: não avaliado
- Evidência: 02/12 20h: Microsoft.NET.Test.Sdk 17.14.1 -> 18.12.0 no SnesGym.Desktop.Tests.csproj; dotnet test 27/27 passed (descoberta intacta)
- Solução sugerida: analisar breaking changes antes de atualizar
- Origem: auditoria deep 45
- Resolvido: 2026-12-02
- Andamento (02/12): dono escolheu atualizar depois da live

### PEND-017 — OBS configurado por MCP depende do dono
- Prioridade: P2
- Categoria: geral
- Data: 2026-12-02
- Local: OBS 33.0.3 (obs-websocket 4455, com senha), escopo de MCP do Claude Code, docs/LIVE.md
- Problema: o dono pediu o OBS configurado por MCP; instalar MCP de terceiro e guardar a senha do obs-websocket pedem autorização. Auditado: `xDarkzx/OBS_MCP` commit 09a71a6 (Apache-2.0, alfa; só `obsws-python` → localhost, senha só por variável de ambiente, log da senha silenciado, sem rede além do OBS; tem ferramentas de transmitir, gravar, chave de transmissão e parâmetros de perfil)
- Impacto: a cena da live ainda é montada à mão no OBS
- Evidência: 02/12 20h: obs_call pelo start.cmd (aet mcp run obs, senha só no DPAPI mcp:obs) respondeu get_scene_list com Começando, Ao vivo e Pausa e get_current_program_scene Ao vivo; a cena Ao vivo mostra o overlay (save_source_screenshot conferida 19:56). Ferramentas aparecem como MCP nas sessões abertas no snes-gym
- Solução sugerida: com autorização, instalar pelo commit fixo (`uvx --from git+https://github.com/xDarkzx/OBS_MCP@09a71a6`) sob `aet mcp run obs --env OBS_PASSWORD`, senha na credencial DPAPI `mcp:obs`, negar `start_stream`, `toggle_stream`, `start_record`, `toggle_record`, `set_stream_service_settings`, `set_profile_parameter`; criar a cena "SNES Gym" com o Browser Source do overlay e o áudio do EmuHawk. Aceite: `aet mcp test obs` ok e a cena aparece no OBS mostrando o overlay
- Origem: snes-gym (live)
- Resolvido: 2026-12-02
- Estado 2026-12-02: dono escolheu instalar. Feito: venv `%LOCALAPPDATA%\obs-mcp\.venv` no commit 09a71a6 (obsws-python 1.8.1, mcp 1.30.0), `start.cmd` com `aet mcp run obs --env OBS_PASSWORD`, deny das 14 ferramentas de transmitir/gravar/chave no projeto (aet; personal-ecosystem aplica no próximo sync). Registrado no escopo local do snes-gym (as duas grafias do caminho, `cmd /c start.cmd`); `aet mcp test` não serve: o obs não está no catálogo do AET.
- Estado 2026-12-02 (19:28): senha do obs-websocket gravada na credencial DPAPI `mcp:obs` (mesmo formato do AET, `%LOCALAPPDATA%\AIEngineTools\secrets`); `aet mcp run obs` conectou no OBS 33.0.3 e o `start.cmd` respondeu ao tools/list com 148 ferramentas. Falta: reiniciar a sessão do Claude Code no snes-gym, conferir as ferramentas do obs nela e criar a cena. Aceite: a cena aparece no OBS mostrando o overlay

### PEND-021 — Live do dkc só abre com --force: Rival v8 abaixo do mínimo
- Prioridade: P3
- Categoria: geral
- Data: 2026-12-02
- Local: src/snes_gym/live (readiness), src/snes_gym/training/rival.py, games/dkc/game.json live.min_progress
- Problema: readiness recusa a live: o Rival v8 chega a 845 px na medição por fases (sorteio-fases) e live.min_progress pede 2000; a live atual roda com --force
- Impacto: sem --force a live não abre
- Evidência: 02/12 20h: readiness(dkc) = ready True, Rival v5 progress 4154 >= live.min_progress 2000 (snes_gym.live.readiness); a live abre sem --force
- Solução sugerida: Dono decide: esperar Rival acima de 2000 px na medição nova ou ajustar min_progress à escala por fases; aceite: snes-gym live dkc abre sem --force
- Origem: ajuste do overlay da live
- Resolvido: 2026-12-02
- Decisão do dono (2026-12-02): manter 2.000 px e esperar um Rival que passe na medição nova; até lá a live roda com --force

### PEND-030 — Overlay: "além do recorde" quebra em 3 linhas com as tags de fase vencida e recorde
- Prioridade: P3
- Categoria: geral
- Data: 2026-12-02
- Local: src/snes_gym/live/overlay.html (.hero, #ghost, #won, #recordBadge)
- Problema: com "N fases vencidas" e "Recorde" visíveis ao lado, a coluna do confronto com o recorde fica estreita e o texto "além do recorde" e "contra o recorde neste ponto" quebram em várias linhas, empurrando a barra de mortes para baixo
- Impacto: salto de layout na live quando a IA passa do recorde depois de vencer uma fase
- Evidência: captura do fake (porta 18799) em .playwright-mcp/fake-banner-1.png, tentativa 67, 90% da fase
- Solução sugerida: no #ghost, `white-space: nowrap` e largura mínima, ou mover "fases vencidas" para a linha das tags de cima; aceite: com as duas tags visíveis, a altura do .hero não muda entre "atrás", "à frente" e "além do recorde"
- Origem: regressão desta sessão (confronto com o recorde)
- Resolvido: 2026-12-02
- Resolução: o fantasma não quebra linha (`white-space: nowrap`, fonte do tempo 24 px) e as tags de fase vencida e recorde ficam empilhadas à direita (`.corner .tags`); medido no fake com 100%, "12 fases vencidas", "Recorde 100%" e os textos "−10,2 s à frente", "além do recorde" e "empatado": altura da linha fixa em 64 px e nada passa da coluna (.playwright-mcp/pend-030-final.png)

### PEND-004 — EmuHawk pode travar se o socket fechar sem QUIT
- Prioridade: P2
- Categoria: geral
- Data: 2026-11-30
- Local: src/lua/bridge.lua, src/snes_gym/bridge/link.py
- Problema: ReceiveString do BizHawk 2.11 não trata recv==0 no prefixo de tamanho; queda do Python pode prender o EmuHawk num laço (risco no VS com humano)
- Impacto: não avaliado
- Evidência: 02/12: EmuHawk aberto pelo motor (instance/start, conectado e dando passo) e o Python morto com taskkill /F: o EmuHawk (PID do inst.process) sumiu em < 3 s, pelo Job Object com kill-on-close do launcher.py; scratchpad dk_orphan.py
- Solução sugerida: No spike, matar o Python no meio da corrida e medir; se travar, trocar comando por caixa de correio em memória nomeada (não bloqueante)
- Origem: sessão inicial neural-rival
- Resolvido: 2026-12-02

### PEND-022 — Curva Como ela evoluiu cai com a campanha
- Prioridade: P3
- Categoria: geral
- Data: 2026-12-02
- Local: src/snes_gym/training/rival.py learning_curve; overlay.html (Como ela evoluiu)
- Problema: a curva usa a mediana de todas as tentativas de treino; com a campanha o treino joga a Ropey e largadas automáticas do meio dela (tentativas curtas), então mostra -460 px desde o início mesmo com a IA melhorando
- Impacto: o vídeo diz que a IA piorou
- Evidência: curva em fases só com tentativas que saem do começo de cada fase (rival.learning_curve, unit fase, max por bloco); tests/test_live.py::test_with_a_campaign_the_curve_measures_how_far...; overlay mostra Fase 1 · 99% → Fase 4 · 28%
- Solução sugerida: curva por fase usando só tentativas que saem da largada inicial de cada fase (ou em % da fase com phase_lengths); aceite: curva sobe quando a IA avança na fase
- Origem: live: som e % da fase
- Resolvido: 2026-12-02

### PEND-012 — DKC: fim de fase sem sinal na RAM
- Prioridade: P2
- Categoria: geral
- Data: 2026-12-02
- Local: configs/games/donkey-kong-country.json, `%LOCALAPPDATA%\SnesGym\games\dkc\game.json`
- Problema: o episódio do DKC termina só na morte (`lives < 5`), na volta ao mapa (`x == 0`) ou no limite de passos; o termo `finish` (+100) nunca paga porque nenhum sinal de fim de fase foi verificado; e a regra `x == 0` (volta ao mapa) contaria a saída da fase como falha
- Impacto: a IA não é recompensada por terminar a fase; o Rival só compara progresso
- Evidência: fim de fase por cleared >= 16 (0x057D) no game.json do dkc, verificado na Jungle Hijinx; termo finish paga: 325+ tentativas finished da Jungle nos runs aovivo de 02/12
- Solução sugerida: quando um modelo (ou você na prévia) chegar ao fim de Jungle Hijinx, salvar largada perto da saída, comparar dumps antes/depois da saída e ligar `end` com `outcome: finished`. Aceite: episódio "finished" no treino ao sair da fase
- Origem: snes-gym (DKC)
- Resolvido: 2026-12-02

### PEND-009 — Treino cai quando um controle USB desconecta
- Prioridade: P2
- Categoria: geral
- Data: 2026-11-30
- Local: src/snes_gym/bridge/launcher.py (config do EmuHawk), src/snes_gym/training/train.py
- Problema: o treino 20261130-192432 morreu aos 7,7 min com `ConnectionResetError`; a última linha do log do EmuHawk é "Disconnecting SDL gamepad ... SimRuito Pedals" e o processo sumiu. O treino não se recupera: salva o modelo, mas não reabre o EmuHawk nem promove
- Impacto: treino longo perdido sem aviso quando um dispositivo USB cai
- Evidência: BizHawkLink converte OSError (ConnectionResetError no envio e na leitura) em LinkError e o ThreadedVecEnv reabre o EmuHawk e segue (tests/test_bridge.py::test_emulator_that_dies_mid_request..., tests/test_training.py::test_emulator_that_stops_answering...); vale no próximo reinício do treino; teste físico de desconectar a pedaleira NOT RUN
- Solução sugerida: confirmar no código do BizHawk 2.11 se dá para desligar a entrada SDL no config da instância de treino (ela não precisa de controle físico); senão, reabrir o EmuHawk e continuar o `learn` do ponto salvo. Aceite: desconectar a pedaleira no meio do treino e o treino seguir
- Origem: limpeza para o GitHub
- Resolvido: 2026-12-02

### PEND-029 — Reabrir a live para a melhor versão ignorar as tentativas do ciclo de vida extra
- Prioridade: P2
- Categoria: geral
- Data: 2026-12-02
- Local: live (`snes-gym live dkc --model best`)
- Problema: a live reaberta às 18h5x já usa a morte por `lives < lives_prev` e o prêmio Subida, mas ainda escolhe a melhor versão e estima a Coral com as tentativas do ciclo (faixa "Melhor versão: Fase 4 · 99%", fase em 3%). `campaign.measured_since` 2026-12-02T18:37 já está no game.json; falta a live rodar o código que o lê. Dono escolheu aplicar na próxima reabertura, sem pausa extra.
- Impacto: faixa da melhor versão e % da Coral errados na tela até reabrir; a live pode seguir uma versão pior.
- Evidência: live reaberta 02/12 ~19h com código novo: faixa Melhor versão Fase 4 · 28% (run 1837-i), Coral em % plausível (recorde 27%), captura obsshot/reopen7.png; Ao vivo, 0 quadros perdidos
- Solução sugerida: na próxima reabertura (Pausa, reabrir, recarregar a fonte, conferir imagem, Ao vivo). Aceite: faixa com valor coerente com as tentativas novas e Coral em % plausível.
- Origem: pedido do dono 02/12
- Resolvido: 2026-12-02

### PEND-028 — Live mostra px na fase sem comprimento conhecido
- Prioridade: P3
- Categoria: geral
- Data: 2026-12-02
- Local: src/snes_gym/live/board.py, overlay.html
- Problema: Na Coral Capers (fase 4, ninguém terminou ainda) o placar e o recorde mostram px enquanto o selo da melhor versão mostra % pela média das fases conhecidas; o dono pediu % no lugar de px.
- Impacto: não avaliado
- Evidência: campaign.level_lengths usado no placar, recorde e selo; tests/test_live.py (2 testes novos), 142 passed, ruff ok; Coral estimada em 6475 (1.792 px = 27%)
- Solução sugerida: Decidir a estimativa de comprimento para fase sem chegada (média das conhecidas ou checkpoint mais distante) e usar a mesma no placar, recorde e selo; aceite: fase 4 mostra % coerente nos três.
- Origem: revisão geral 02/12
- Resolvido: 2026-12-02

### PEND-027 — Overlay: curva 'Como ela evoluiu' mistura px de fases diferentes
- Prioridade: P3
- Categoria: geral
- Data: 2026-12-02
- Local: src/snes_gym/training/rival.py (learning_curve) e live/board.py
- Problema: Com a campanha avançando, a curva compara o progresso em px de fases diferentes: na Coral Capers mostra '-308 px desde o início' embora a IA tenha passado 3 fases
- Impacto: não avaliado
- Evidência: curva em fases (campaign.position_reader + learning_curve); no ar 17:27 'Fase 1 · 66%' até 'Fase 4 · 28%', '3 fases vencidas desde o zero'; pytest passa
- Solução sugerida: Medir a curva em distância de campanha (soma do tamanho das fases já passadas + progresso na fase) ou em fases + %; aceite: curva sobe ao passar de fase; vale ao reabrir a live
- Origem: sessão
- Resolvido: 2026-12-02

### PEND-026 — Live: provar % da fase 2 e seguir em frente na Ropey
- Prioridade: P3
- Categoria: geral
- Data: 2026-12-02
- Local: src/snes_gym/live/board.py (phase_lengths)
- Problema: Código pronto e testado, mas o worker da live no ar roda o código antigo: (1) tamanho da fase pelas largadas do caminho, a fase 2 (Ropey) segue em px; (2) ao perder, a live volta para a fase 1 em vez de repetir a fase que alcançou
- Impacto: não avaliado
- Evidência: live reaberta 17:09; overlay no ar 'Fase 2: Ropey Rampage 8% da fase, recorde 10%'; perdas 24-31 na Ropey seguidas de nova tentativa na Ropey (live/dkc/episodes.jsonl sessão 20261202-170932)
- Solução sugerida: Ao fim da transmissão (ou com o supervisor do PEND-025), reabrir a live; aceite: na Ropey o overlay mostra % e recorde em %, e depois de perder na Ropey a tentativa seguinte larga da Ropey
- Origem: sessão
- Resolvido: 2026-12-02
- Andamento (02/12 17h09): live reaberta com o código novo (dono escolheu, 27 s na cena Pausa, 0 quadro perdido); fase 1 em % no overlay. Falta ver a IA chegar na Ropey: aceite acima no `live/dkc/episodes.jsonl` (sessão 20261202-1709…) e no overlay

### PEND-024 — DKC: caminho no mapa da Ropey para a Reptile Rumble
- Prioridade: P2
- Categoria: geral
- Data: 2026-12-02
- Local: game.json campaign.between (dkc)
- Problema: Depois da Ropey o B do between entra na cabana do Cranky; o estado da Reptile gravou o Cranky (quarentena em scratchpad look4q). Com enter_check a largada errada agora é descartada, mas a campanha para na Ropey até achar os botões certos.
- Impacto: não avaliado
- Evidência: dkc-reptile-rumble.State gravado 17:07:16 pela rota enter (campaign.jsonl dkc-aovivo-20261202-1702-c next_level moved 155); carregado mostra a caverna da Reptile e anda 155 px; treino já gravou checkpoints até auto3600
- Solução sugerida: quando o Rival vencer a Ropey, conferir no campaign.jsonl `next_level` sem `rejected` e o dk_look mostrando a Reptile; aí fechar
- Origem: preexistente
- Resolvido: 2026-12-02
- Andamento (02/12 17h): caminho achado e configurado como `enter` próprio da Reptile (esperar 120, Down 25, esperar 60, B, esperar 120). Prova: saindo do Cranky, Down mostra "Reptile Rumble" no mapa e o B entra na caverna (andou 155 px); no fase9, 120 passos + B depois da Ropey caiu no Cranky, então o Kong para nesse ponto. Falta a prova ponta a ponta: a IA vencer a Ropey no treino.
- Andamento (02/12 17h07): o `dkc-reptile-rumble.State` das 15:58 ainda era a cabana do Cranky (carregado: andou 0, tela do Cranky); renomeado para `dkc-reptile-rumble-invalido-cabana-cranky.State`, fora do treino e da live. A largada nova sai pela rota `enter` quando alguém vencer a Ropey (o treino agora pratica a Ropey com `ahead_share` 0,25).

### PEND-018 — Avaliação e live jogam com argmax, bem pior que o treino
- Prioridade: P2
- Categoria: qualidade
- Data: 2026-12-02
- Local: src/snes_gym/training/rival.py; cli/workers.py (watch/live)
- Problema: O Rival e a live usam a ação mais provável (determinística), mas o treino joga sorteando. No dkc-live2 a mediana do treino chegou a 4.338 px e nenhum checkpoint passou o Rival v4 na avaliação (melhor 3.576 contra 3.584); o model.zip final fez 318 em argmax.
- Impacto: Treino melhora e o Rival não sobe; a live mostra uma IA pior que a treinada
- Evidência: avaliação e live sorteiam (sample_action; Rival por mediana de 5, campeão antigo remedido); dkc-jogador promoveu model.zip (4.661 px) e model_1100000_steps (5.036 px, Rival v6) contra mediana de treino 4.646 no último quarto; testes em test_training.py
- Solução sugerida: Dono escolhe: avaliar e jogar a live sorteando (mediana de N tentativas) ou manter argmax e treinar mais. Aceite: um checkpoint do treino atual promovido e a live com mediana perto da do treino.
- Origem: sessão snes-gym 02/12
- Resolvido: 2026-12-02

### PEND-019 — DKC: sinal de inimigo derrotado para recompensar
- Prioridade: P2
- Categoria: funcionalidade
- Data: 2026-12-02
- Local: configs/games/donkey-kong-country.json (signals/rewards)
- Problema: O dono quer pontos por derrotar inimigos. A tabela de objetos em WRAM 0x11A5 + 2n guarda o tipo (39 = Gnawty) e zera no golpe de rolamento (passo 42), mas também zera quando o objeto sai da tela; 0x130F + 2n idem. Sem distinguir, a recompensa pagaria por deixar o inimigo para trás.
- Impacto: IA sem incentivo para derrotar inimigos
- Evidência: defeats 0x1E17 (sobe a cada derrota, não na saída de tela): replay pelo GameEnv paga +3 nos passos 42/114/243 (rolando) e 39/109 (pulando), nada em 124/174; termo 'Derrota inimigo' no preset e no game.json
- Solução sugerida: Achar o estado de derrota do objeto (campo de animação ou velocidade do slot) comparando derrota e saída da tela com o mesmo inimigo; aceite: corrida roteirizada com 3 derrotas e 3 saídas de tela paga só as 3 derrotas
- Origem: sessão snes-gym 02/12
- Resolvido: 2026-12-02

### PEND-016 — Pastas __pycache__ do pacote antigo no disco
- Prioridade: P4
- Categoria: geral
- Data: 2026-12-02
- Local: src/rainbow_gradient/, tests/__pycache__
- Problema: só sobraram `__pycache__` (ignorados pelo Git); a remoção recursiva foi bloqueada pelo hook de segurança e pede autorização
- Impacto: nenhum no código; pasta vazia de nome antigo
- Evidência: src/rainbow_gradient removido com AUTORIZO A-571319 (só .pyc); Test-Path = False
- Solução sugerida: apagar `src/rainbow_gradient` com AUTORIZO
- Origem: snes-gym
- Resolvido: 2026-12-02

### PEND-014 — Repositório no GitHub ainda se chama rainbow-gradient
- Prioridade: P3
- Categoria: geral
- Data: 2026-12-02
- Local: github.com/luangrezende/rainbow-gradient; badges do README
- Problema: o projeto virou snes-gym, mas o nome do repositório remoto (e os badges que apontam para ele) seguem o antigo; renomear é ação externa e pede autorização
- Impacto: nome do repositório diferente do projeto
- Evidência: gh repo rename: github.com/luangrezende/snes-gym (PUBLIC); remote origin e badges dos READMEs atualizados
- Solução sugerida: `gh repo rename snes-gym` com AUTORIZO, depois `git remote set-url` e trocar os badges dos READMEs
- Origem: snes-gym
- Resolvido: 2026-12-02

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
- Resolvido: 2026-12-02 — retirado: o adaptador MK64 saiu do código na troca para snes-gym (foco só SNES).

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
- Resolvido: 2026-12-02 — retirado: mapa MK64 removido junto com o adaptador; jogos novos usam preset com procedência.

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
- Resolvido: 2026-12-02 — retirado: o comando OBSERVE saiu da ponte (protocolo v2 só STEP/READ/LOAD/SAVE/DUMP/SPEED/QUIT).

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
- Resolvido: 2026-12-02 — retirado: a spec Neural Rival deu lugar ao snes-gym (jogos por definição, telas Jogos/Configurar/Treino/Assistir/Ambiente); o que falta virou itens concretos abaixo.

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
- Resolvido: 2026-12-02 — o Rival v4 terminou a corrida com o contador de volta 128→129→130→131→132→133 (passos 249/467/733/954/1193); o preset `configs/games/super-mario-kart.json` termina em `lap >= 133`.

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
