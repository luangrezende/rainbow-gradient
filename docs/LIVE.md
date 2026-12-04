# Live

`snes-gym live <jogo>` (ou **Assistir → Ao vivo** no app) põe o Rival jogando em tempo real, com som, e serve um
overlay local para o Browser Source do OBS.

## Quando abre

A live só abre quando a IA joga o mínimo: o Rival termina a largada na avaliação ou chega ao `live.min_progress` do
jogo (no editor, **Geral → Live: progresso mínimo do Rival**). Antes disso o comando sai com BLOCKED e diz quanto falta.
`--force` abre mesmo assim, para testar a cena. `--model latest` (com `--force`) joga o checkpoint mais novo do treino
em andamento e troca a cada checkpoint: é a live de uma IA começando do zero, que espera o primeiro checkpoint com o
overlay já no ar. `--model best` joga o checkpoint do treino que chegou mais longe: cada tentativa do treino conta
para o último checkpoint gravado antes dela, a nota é até onde a melhor chegou (como a curva) e só entra checkpoint
com 20 tentativas medidas; empate fica com o mais novo. `campaign.measured_since` (data ISO) tira da escolha da
melhor versão e do tamanho estimado de fase não terminada as tentativas medidas antes dela (a curva continua com elas). Tempo, tentativas, curva e a melhor versão contam só a rede em uso: do treino mais novo, seguindo de qual
modelo cada um retomou, até o último treino sem `--resume`; retomar de um modelo antigo deixa de fora o ramo abandonado.

```json
"live": { "min_progress": 2000 }
```

O DKC pede 2.000 px, acima da mediana da política aleatória (1.609 px). Um Rival novo promovido por um treino entra
no episódio seguinte, sem reabrir a live.

## Overlay

`http://127.0.0.1:18765/` (outra porta com `--port`), feito para 1920 × 1080:

- à esquerda, a tela do jogo em 4:3;
- no meio da tela, um aviso por 3,5 s: "Novo recorde!" (ao passar do recorde e no fim da tentativa), "Quase!" (parou
  a menos de 3% dele), "Fase vencida!" e "IA atualizada!" (a live trocou para outra versão do treino, com até onde
  ela chega); com a página aberta no meio de uma tentativa, só compara a partir da próxima;
- na legenda da faixa do treino, "próxima versão em m:ss": quando o treino grava o próximo checkpoint (um intervalo de
  `checkpoint_every` depois do último, na velocidade atual). Gravar não é a live trocar: com `--model best` ela troca
  só quando uma versão medida chega mais longe, e aí vem o "IA atualizada!";
- embaixo da tela, os pontos da tentativa: o total, os 3 ganhos e as 3 punições que mais pesaram, em colunas de largura
  fixa; um termo só toma a vaga de outro se ficar bem maior; termo de evento (marco, bananas, morte) acende no passo em que paga;
- à direita, o nome do jogo com o selo "SNES" com o console Super Famicom visto de cima em pixel art e dois
  blocos separados: a tentativa atual, sem título, e **Treino** (o histórico);
- na tentativa: selos com ícone, "Fase N: nome" (com campanha), "Tentativa N" e, com uma caveira, quantas
  vezes a IA da live já morreu nessa fase (todas as lives, contadas do `episodes.jsonl` da live; some com zero); quanto da fase ela já percorreu, em % (o tamanho da fase é a
  distância mediana de chegada das tentativas de treino que a terminaram saindo do começo; sem nenhuma, a de quem
  terminou saindo de uma largada gravada no caminho, somada ao progresso dela; fase que nenhum treino terminou usa a média das medidas, ou a tentativa mais distante saída do começo dela se for maior; sem nenhuma medida fica em px); com `campaign.checkpoint_climb` a distância de cada tentativa é o avanço em x mais a altura subida (o recorde do termo de altura), para o poço vertical da Coral Capers contar; no canto, "N fases vencidas" desde que a live abriu (bandeira, some com
  zero) e o recorde da fase com um troféu; "O que ela vê" (os olhos da IA), o quadro que a rede recebe, em cor ou cinza como o `perception.grayscale` do jogo (em 2×, com amarelo onde a última camada
  convolucional da policy mais acende, média curta entre quadros, e uma mira que desliza até o centro desse brilho e
  some sem ponto forte; worker antigo sem esse mapa mostra o que se moveu no empilhamento) e, ao lado, só a ação mais provável com os botões e a
  chance em %; e um controle do Super Famicom visto de frente em pixel art (logo "Nintendo / SNES-GYM") que acende o que a
  IA aperta;
- em Treino: "Evolução", desde que a IA começou do zero: com campanha, até onde no jogo a melhor tentativa de
  cada trecho chegou saindo do começo de uma fase ("Fase 4 · 28%"); sem
  campanha, a distância mediana e quantas vezes ela vai mais longe que no início; no título, um relógio com o tempo somado de todos os treinos do jogo
  (corre enquanto há treino) e o total de tentativas.

Logs da live em `%LOCALAPPDATA%\SnesGym\live\<jogo>\` (`episodes.jsonl`, `campaign.jsonl`, `reward-changes.jsonl`),
fora de `runs\` para não entrar nas curvas do treino.

Recado do dono: `snes-gym live-say <jogo> "texto"` põe um selo de aviso (ícone de alerta amarelo) embaixo da tela do
jogo, até 140 caracteres numa linha, e ela fica até trocar o texto; `snes-gym live-say <jogo>` sem texto tira. O comando grava
`%LOCALAPPDATA%\SnesGym\live\<jogo>\aviso.txt` (dá para editar o arquivo à mão; apagar tira o recado) e a live
lê o arquivo a cada 0,5 s, sem reiniciar.

Meta de inscritos: `snes-gym live-goal <jogo> 12 20` põe "12/20 inscritos" com uma barrinha no canto de cima à
direita da tela do jogo; `snes-gym live-goal <jogo>` sem números tira. O número é o que o dono digitar (não consulta o
YouTube); o comando grava `meta.txt` na mesma pasta do recado, lido do mesmo jeito.

Ajuste durante a live: mudar peso, ligar/desligar, criar ou tirar recompensa no game.json (pelo app ou à mão) vale
no treino no passo seguinte e aparece no topo da live por alguns segundos ("Peso ajustado: Letra KONG +8 → +8,5",
"Recompensa nova: …", "Recompensa desligada: …", "Regra ajustada: …" quando muda só a condição, a janela ou a escalada), com um sininho. O som sai pelo navegador da fonte: no OBS,
"Controlar áudio pelo OBS" (`reroute_audio`) ligado na fonte do overlay põe o sininho na transmissão.

O desenho do controle sai de `tools/pixel_pad.py`, que regrava o trecho entre `pad:begin` e `pad:end` do
`overlay.html` e do `pause.html`.

A tela vem de `/video` (PNG em `multipart/x-mixed-replace`) com todo quadro do emulador, 60 fps, o teto do SNES; a
IA continua decidindo a cada `action_repeat` quadros. O resto do painel anda pelo SSE.

Com `?screen=off` a área da tela fica transparente, para usar a captura da janela do EmuHawk (60 fps) por baixo. O
servidor só escuta em 127.0.0.1 e só serve a página, `/state` (JSON), `/events` (SSE), `/video` e `/treino`: uma
faixa JPEG com os 5 primeiros emuladores do treino em andamento lado a lado (128×112 cada, o tamanho na tela; cantos e vão
recortados por máscara no overlay, com o papel de cada um embaixo), em multipart como o vídeo, a cada quadro novo (até 30 por segundo, o que o treino grava). Os quadros vêm da memória
compartilhada `snesgym-<jogo>-treino` que o treino grava; sem treino, ou com o treino parado há 2 s, não sai quadro.

## Página do treino

`snes-gym train-view <jogo>` abre no navegador `http://127.0.0.1:18766/` (`--port`, `--no-open`): todos os emuladores
do treino em andamento jogando, cada um com o seu papel (ou o nome e a cor da personalidade), e em cima tentativas, passos/s das últimas atualizações do PPO,
avanço mediano e maior avanço e quanto morreu, travou e venceu nas últimas 200 tentativas. Só lê a memória de quadros e
os arquivos do run; não precisa da live nem do OBS. Os quadros chegam numa grade única (`/grade`, uma conexão só) e a
página recorta cada emulador: 4 por linha na tela larga, 2 abaixo de 900 px, 1 abaixo de 360 px.

## Som

A live abre o EmuHawk com som numa config própria (`emuhawk-live.ini`); os outros modos seguem mudos. `--mute` tira
o som. No OBS, capture o áudio do aplicativo EmuHawk.

## OBS

`uv run python tools/obs_scenes.py` grava a coleção de cenas **SNES Gym** no OBS (`basic/scenes/SNES_Gym.json`;
aparece em **Coleção de cenas** quando o OBS abre de novo). Não mexe no perfil: conta do YouTube, chave e codificador
seguem os do dono. As páginas são de 1920 × 1080; num canvas maior (o do perfil em uso, ou `--canvas 2560x1440`) o
navegador do OBS renderiza no tamanho do canvas com zoom, para o texto sair nítido. Cenas, com atalho
Ctrl+Alt+1/2/3:

1. **Começando**: `pause.html?modo=inicio`.
2. **Ao vivo**: o overlay e o **Som do jogo**, captura de áudio do programa `EmuHawkLive.exe`. A live roda o EmuHawk
   por essa cópia (o motor a cria e mantém igual ao `EmuHawk.exe`); os emuladores do treino abrem a mesma janela com o
   mesmo título, e só pelo nome do programa o OBS acha a live sem pegar um deles.
3. **Pausa**: `pause.html` ("Já voltamos": a IA está sendo atualizada), com a mesma fonte do overlay por baixo, coberta.
   Assim o overlay segue ativo durante a pausa: reabrir a live, recarregar a fonte e conferir pela captura da fonte
   (`save_source_screenshot` de "Overlay da live") que o jogo aparece antes de voltar para Ao vivo. Fonte de navegador
   fora do programa não renderiza, e a captura dela mostra o último quadro velho.

Áudio do PC e microfone entram mudos na coleção: só o som do jogo vai para a transmissão até o dono ligar o resto.

Opcional na cena Ao vivo: Window Capture do EmuHawk sob o overlay, com `?screen=off` na URL.

`snes-gym live-session <jogo> [argumentos do live]` (ex.: `live-session dkc --force --model best`) segura a live no ar:
reabre o worker se ele cair (espera 1, 2, 4… até 30 s quando ele sai logo depois de abrir) e, ao criar o arquivo
`restart` em `%LOCALAPPDATA%\SnesGym\live\<jogo>\`, troca o processo para carregar código novo; o arquivo `stop` encerra
a sessão. O overlay reconecta sozinho e, enquanto o worker sobe (~6 s: o EmuHawk abre junto com o import do torch e a carga do modelo; caiu
depois de rodar, reabre na hora), mostra "A IA está sendo atualizada. Volta a
jogar em instantes." no lugar da tela, sem trocar de cena.

A tela de pausa serve para quando a live ainda não começou ou quando é preciso mexer em algo sem que o público veja.
A página não fala com o servidor da live, então a live pode cair, reiniciar ou nem estar aberta por baixo. O controle
em pixel art aperta uma sequência em loop para mostrar que a transmissão não travou; o desenho é o mesmo do overlay
(`tools/pixel_pad.py` grava os dois). Os atalhos Ctrl+Alt+1/2/3 trocam de cena sem abrir a janela do OBS.

Para o Claude configurar o OBS sozinho existe o caminho por MCP: obs-websocket v5 (porta 4455, com senha) e o servidor
MCP auditado `xDarkzx/OBS_MCP` no commit `09a71a6`, com a senha entregue por `aet mcp run obs --env OBS_PASSWORD`
(credencial DPAPI `mcp:obs`, nunca em arquivo) e as ferramentas de transmitir, gravar e mudar a chave de transmissão
negadas. Instalar o MCP e guardar a senha dependem do dono.
