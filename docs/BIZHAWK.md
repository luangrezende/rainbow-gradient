# BizHawk: fatos verificados para a ponte

Fonte: código do BizHawk na tag `2.11` (commit `427556b5`) e a lista oficial de funções Lua
(tasvideos.org/BizHawk/LuaFunctions). Versão usada: 2.11.1 com o core BSNES.

| Assunto | Fato | Onde |
|---|---|---|
| Flags de linha de comando | `--socket-ip`, `--socket-port` (aceitam `_`), `--socket-udp`, `--mmf`, `--lua`, `--load-state`, `--load-slot`, `--config`, `--chromeless`, `--userdata k:v;k:v`; ROM por último | `BizHawk.Client.Common/ArgParser.cs` |
| Quem conecta | O EmuHawk é o **cliente**: conecta no IP/porta ao abrir. O Python precisa estar escutando antes | `SocketServer` ctor → `Connect()` |
| Enquadramento | Nos dois sentidos: `"<n> " + payload` (n em base 10) | `SocketServer.ReceiveString/SendString` |
| Timeout | `socketServerSetTimeout` muda o socket atual; reconexão cria socket novo e perde o timeout | `SetTimeout`, `ReinitSocket` |
| Erro de recepção | `ReceiveString` devolve `""` em qualquer exceção (inclui timeout) | idem |
| Risco | Se a conexão fecha, o laço do prefixo não checa `recv == 0` e pode girar para sempre → mandar `QUIT` antes de fechar | idem |
| `socketServerIsConnected` | Só devolve a flag guardada, não sonda o socket | `CommLuaLibrary.cs` |
| Screenshot por IPC | `MakeScreenshotImage()` = buffer de vídeo do core, **sem OSD nem desenho Lua**, codificado pelo `ImageConverter` (PNG) | `MainForm.cs` `NetworkingTakeScreenshot` |
| `comm.mmfScreenshot()` | Grava esse PNG na memória nomeada `--mmf` (`MemoryMappedFile.CreateOrOpen`) e devolve o tamanho | `MemoryMappedFiles.cs` |
| Botões SNES | `P{n} Up, Down, Left, Right, B, A, Y, X, L, R, Select, Start` | `bridge.lua` (`BUTTONS`) |
| `joypad.set(t, controller)` | Com `controller`, só os botões daquela porta; **sem** ele percorre todas as portas (des-sobrescreve as outras) | `JoypadApi.Set` |
| `userdata.get` | Devolve `nil` se a chave não existe | `UserDataLuaLibrary.cs` |

## Medido no core real

- Mesmo savestate, mesma sequência de botões: 0 de 8.192 bytes de WRAM diferentes (SMK).
- Ida e volta de um `STEP` com o quadro: ~16 ms a 100%; ~100 passos/s com `repeat=4` a 800%.
- Controle 2 do BSNES só existe com `RightPort` ligado no config da instância (`launcher.emuhawk_config`).
