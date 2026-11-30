from __future__ import annotations

import contextlib
import json
import re
import subprocess
import sys
import uuid
from dataclasses import dataclass, field
from pathlib import Path

from rainbow_gradient.bridge.link import BizHawkLink

BRIDGE_LUA = Path(__file__).resolve().parents[2] / "lua" / "bridge.lua"


def _kill_with_parent(process: subprocess.Popen[bytes]) -> object | None:
    """Põe o processo num Job Object do Windows que o encerra quando este processo Python acabar.

    Sem isso, um worker morto à força deixaria o EmuHawk aberto e órfão. Devolve o handle do job (manter vivo).
    """
    if sys.platform != "win32":
        return None
    import ctypes
    from ctypes import wintypes

    class IoCounters(ctypes.Structure):
        _fields_ = [
            (n, ctypes.c_ulonglong)
            for n in (
                "ReadOperationCount",
                "WriteOperationCount",
                "OtherOperationCount",
                "ReadTransferCount",
                "WriteTransferCount",
                "OtherTransferCount",
            )
        ]

    class BasicLimits(ctypes.Structure):
        _fields_ = [
            ("PerProcessUserTimeLimit", ctypes.c_int64),
            ("PerJobUserTimeLimit", ctypes.c_int64),
            ("LimitFlags", wintypes.DWORD),
            ("MinimumWorkingSetSize", ctypes.c_size_t),
            ("MaximumWorkingSetSize", ctypes.c_size_t),
            ("ActiveProcessLimit", wintypes.DWORD),
            ("Affinity", ctypes.c_size_t),
            ("PriorityClass", wintypes.DWORD),
            ("SchedulingClass", wintypes.DWORD),
        ]

    class ExtendedLimits(ctypes.Structure):
        _fields_ = [
            ("BasicLimitInformation", BasicLimits),
            ("IoInfo", IoCounters),
            ("ProcessMemoryLimit", ctypes.c_size_t),
            ("JobMemoryLimit", ctypes.c_size_t),
            ("PeakProcessMemoryUsed", ctypes.c_size_t),
            ("PeakJobMemoryUsed", ctypes.c_size_t),
        ]

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateJobObjectW.restype = wintypes.HANDLE
    job = kernel32.CreateJobObjectW(None, None)
    if not job:
        return None
    info = ExtendedLimits()
    info.BasicLimitInformation.LimitFlags = 0x2000  # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
    ok = kernel32.SetInformationJobObject(wintypes.HANDLE(job), 9, ctypes.byref(info), ctypes.sizeof(info))
    handle = wintypes.HANDLE(int(process._handle))  # type: ignore[attr-defined]
    if not ok or not kernel32.AssignProcessToJobObject(wintypes.HANDLE(job), handle):
        kernel32.CloseHandle(wintypes.HANDLE(job))
        return None
    return job


BSNES_CORE = "BizHawk.Emulation.Cores.Nintendo.BSNES.BsnesCore"


def two_player_config(emuhawk: Path, target: Path) -> Path | None:
    """Como quiet_config, mais o controle 2 do SNES ligado como gamepad (o BSNES do BizHawk deixa a porta 2 vazia).

    Arquivo separado: os savestates de 1 jogador foram criados com a porta 2 vazia e continuam no config padrão."""
    path = quiet_config(emuhawk, target)
    if path is None:
        return None
    data = json.loads(path.read_text(encoding="utf-8"))
    sync = data.setdefault("CoreSyncSettings", {})
    if sync.get(BSNES_CORE, {}).get("RightPort") != 1:
        sync[BSNES_CORE] = {**sync.get(BSNES_CORE, {}), "RightPort": 1}
        path.write_text(json.dumps(data, indent=2), encoding="utf-8")
    return path


def quiet_config(emuhawk: Path, target: Path) -> Path | None:
    """Config do EmuHawk só destas instâncias: sem o aviso de Administrador e sem som.

    O EmuHawk continua rodando com o privilégio de quem o abre; só a caixa de aviso deixa de aparecer.
    LastWrittenFrom igual à versão evita a outra caixa, a de config de versão diferente. Os demais campos ficam no
    padrão do BizHawk.
    """
    version = re.search(r"(\d+\.\d+(?:\.\d+)?)$", emuhawk.parent.name)
    if version is None:
        return None
    data: dict[str, object] = {}
    if target.is_file():
        with contextlib.suppress(ValueError):
            data = json.loads(target.read_text(encoding="utf-8"))
    wanted = {"LastWrittenFrom": version.group(1), "SkipSuperuserPrivsCheck": True, "SoundEnabled": False}
    if all(data.get(k) == v for k, v in wanted.items()):
        return target
    data.update(wanted)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(data, indent=2), encoding="utf-8")
    return target


@dataclass(slots=True)
class EmuHawkInstance:
    """Uma instância isolada: porta, memória nomeada e diretório próprios. Só encerra o processo que abriu.

    Sem ROM o EmuHawk roda o NullEmulator: serve para provar a ponte, não o jogo.
    """

    emuhawk: Path
    rom: Path | None
    workdir: Path
    player: int = 2
    timeout_ms: int = 5000
    savestate: Path | None = None
    chromeless: bool = False
    config: Path | None = None
    setup_ports: tuple[int, ...] = ()
    """Portas extras controladas só no preparo de savestates (menus de 2 jogadores). Nunca em jogo contra humano."""
    link: BizHawkLink | None = field(default=None, init=False)
    process: subprocess.Popen[bytes] | None = field(default=None, init=False)
    job: object | None = field(default=None, init=False)

    def command(self, port: int, mmf_name: str) -> list[str]:
        args = [
            str(self.emuhawk),
            "--socket-ip=127.0.0.1",
            f"--socket-port={port}",
            f"--mmf={mmf_name}",
            f"--lua={BRIDGE_LUA}",
            f"--userdata=player:{self.player};timeout_ms:{self.timeout_ms}"
            + (f";setup_ports:{'-'.join(map(str, self.setup_ports))}" if self.setup_ports else ""),
        ]
        if self.config is not None:
            args.append(f"--config={self.config}")
        if self.chromeless:
            args.append("--chromeless")
        if self.savestate is not None:
            args.append(f"--load-state={self.savestate}")
        if self.rom is not None:
            args.append(str(self.rom))
        return args

    def start(self, connect_timeout_s: float = 90.0) -> BizHawkLink:
        if not self.emuhawk.is_file():
            raise FileNotFoundError(f"EmuHawk não encontrado: {self.emuhawk}")
        if self.rom is not None and not self.rom.is_file():
            raise FileNotFoundError(f"ROM não encontrada: {self.rom}")
        self.workdir.mkdir(parents=True, exist_ok=True)
        if self.config is None:
            from rainbow_gradient.settings import data_home

            self.config = quiet_config(self.emuhawk, data_home() / "emu" / "rainbow-gradient-emuhawk.ini")
        mmf_name = f"rainbow-gradient-{uuid.uuid4().hex[:12]}"
        link = BizHawkLink(port=0, mmf_name=mmf_name)
        with (self.workdir / "emuhawk.log").open("ab") as log:
            self.process = subprocess.Popen(
                self.command(link.port, mmf_name),
                cwd=self.emuhawk.parent,
                stdout=log,
                stderr=subprocess.STDOUT,
            )
        self.job = _kill_with_parent(self.process)
        try:
            link.accept(timeout_s=connect_timeout_s)
        except Exception:
            link.close()
            self.stop()
            raise
        self.link = link
        return link

    def stop(self, grace_s: float = 10.0) -> None:
        if self.link is not None:
            self.link.close()
            self.link = None
        if self.process is not None and self.process.poll() is None:
            self.process.terminate()
            try:
                self.process.wait(timeout=grace_s)
            except subprocess.TimeoutExpired:
                self.process.kill()
                self.process.wait(timeout=grace_s)
        self.process = None
        if self.job is not None:
            import ctypes

            ctypes.WinDLL("kernel32").CloseHandle(self.job)
            self.job = None
