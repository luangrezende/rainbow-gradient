# Pesquisa e escolhas

| Item | Decisão | Motivo |
|---|---|---|
| Emulador | BizHawk 2.11.1 (EmuHawk), core N64 a escolher entre Mupen64Plus e Ares64 no spike | API Lua oficial com socket, memória nomeada, savestate, frameadvance, joypad por porta; MIT; ativo |
| Ponte | Script Lua próprio (`src/lua/bridge.lua`) | `bizhook` (PyPI) e `birds-eye` cobrem só parte da API; protocolo próprio permite porta única, watchdog e QUIT |
| ML base | NumPy, OpenCV headless 5.1, Gymnasium 1.4 (travados no `uv.lock`) | Leves, sem GPU; suficientes para percepção, ambiente e neuroevolução |
| ML pesado | PyTorch 2.14.1+cu130, Stable-Baselines3 2.9.2, sb3-contrib 2.9.2 (extra `ml`, índice CUDA oficial do PyTorch) | PPO/BC com CNN na RTX 4090; driver 621 suporta CUDA 13; instalado com autorização do dono |
| Instalação do BizHawk | Zip portátil do release 2.11.1 em `%LOCALAPPDATA%\RainbowGradient\emu`, SHA-256 conferido com o digest do GitHub | Sem instalador nem admin; fora do repositório |
| Referência própria | neural-network-circuit-game @ `9f2ae8b` (MIT) | GA com elitismo, novatos aleatórios e mutação adaptativa; ES com média ponderada log (tipo CMA). Conceitos reaproveitados, código reescrito para vetores e checkpoint |
| TensorKart | Só referência conceitual de imitação | Antigo; não se assume compatibilidade |

Nenhum código externo foi copiado para este repositório. Nenhuma ROM, BIOS ou savestate foi baixado.
