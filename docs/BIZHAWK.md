# BizHawk: fatos verificados para a ponte

Fonte: código do BizHawk na tag `2.11` (commit `427556b5`), lido em 2026-11-30, e a lista oficial de funções Lua
(tasvideos.org/BizHawk/LuaFunctions). Versão estável mais recente encontrada: 2.11.1. Tudo aqui foi lido no
código; o comportamento em execução ainda precisa do spike (PEND-001).

| Assunto | Fato | Onde |
|---|---|---|
| Flags de linha de comando | `--socket-ip`, `--socket-port` (aceitam `_`), `--socket-udp`, `--mmf`, `--lua`, `--load-state`, `--load-slot`, `--config`, `--chromeless`, `--userdata k:v;k:v`; ROM por último | `BizHawk.Client.Common/ArgParser.cs` |
| Quem conecta | O EmuHawk é o **cliente**: conecta no IP/porta ao abrir. O Python precisa estar escutando antes | `SocketServer` ctor → `Connect()` |
| Enquadramento | Nos dois sentidos: `"<n> " + payload` (n em base 10) | `SocketServer.ReceiveString/SendString` |
| Timeout | `socketServerSetTimeout` muda o socket atual; reconexão cria socket novo e perde o timeout | `SetTimeout`, `ReinitSocket` |
| Erro de recepção | `ReceiveString` devolve `""` em qualquer exceção (inclui timeout) | idem |
| Risco | Se a conexão fecha, o laço do prefixo não checa `recv == 0` e pode girar para sempre → mandar `QUIT` antes de fechar (PEND-004) | idem |
| `socketServerIsConnected` | Só devolve a flag guardada, não sonda o socket | `CommLuaLibrary.cs` |
| Screenshot por IPC | `MakeScreenshotImage()` = buffer de vídeo do core, **sem OSD nem desenho Lua**, codificado pelo `ImageConverter` (PNG) | `MainForm.cs` `NetworkingTakeScreenshot` |
| `comm.mmfScreenshot()` | Grava esse PNG na memória nomeada `--mmf` (`MemoryMappedFile.CreateOrOpen`) e devolve o tamanho | `MemoryMappedFiles.cs` |
| Botões N64 | `P{n} A, B, Z, R, L, Start, DPad U/D/L/R, C Up/Down/Left/Right`; eixos `P{n} X Axis`, `P{n} Y Axis` em −128..127 | `N64Input.cs` |
| `joypad.set(t, controller)` | Com `controller`, só os botões daquela porta; **sem** ele percorre todas as portas (des-sobrescreve as outras) | `JoypadApi.Set` |
| `joypad.setanalog` | Fica preso (autohold) até mudar; `nil` solta | `JoypadApi.SetAnalog` |
| `userdata.get` | Devolve `nil` se a chave não existe | `UserDataLuaLibrary.cs` |

## Hipóteses a provar no spike

1. `joypad.get()` logo depois de `emu.frameadvance()` devolve o input usado no frame que acabou (PEND-005).
2. Latência de PNG encode + decode por frame (320x240) cabe em 60 Hz.
3. Determinismo de savestate no Mupen64Plus para Luigi Raceway (mesma sequência de ações, mesmo frame final).
4. Mupen64Plus vs Ares64 para MK64: compatibilidade, velocidade sem throttle, determinismo.
5. Layout da tela no VS de 2 jogadores (calibrar `versus_viewports`, nunca supor).
