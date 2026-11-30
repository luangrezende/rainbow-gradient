"""Lado Python da ponte contra um par TCP roteirizado. Não é o EmuHawk: a integração real fica em test_emulator."""

import json
import mmap
import socket
import sys
import threading
import uuid

import cv2
import numpy as np
import pytest

from rainbow_gradient.bridge import protocol as p
from rainbow_gradient.bridge.link import BizHawkLink, LinkError, NamedMemory
from rainbow_gradient.core.contracts import ControllerCommand


def _png(h=24, w=32):
    img = np.zeros((h, w, 3), np.uint8)
    img[:, :, 2] = 200  # vermelho em BGR
    return cv2.imencode(".png", img)[1].tobytes()


class ScriptedLua(threading.Thread):
    def __init__(self, port, replies, hello="HELLO 1 2 N64 HASH 0"):
        super().__init__(daemon=True)
        self.port, self.replies, self.hello = port, replies, hello
        self.received: list[str] = []
        self.release = threading.Event()

    def run(self):
        s = socket.create_connection(("127.0.0.1", self.port), timeout=5)
        dec = p.FrameDecoder()
        s.sendall(p.frame(self.hello))
        for reply in self.replies:
            msgs: list[str] = []
            while not msgs:
                msgs = dec.feed(s.recv(4096))
            self.received.extend(msgs)
            rid = msgs[0].split(" ")[1]
            if reply is not None:
                s.sendall(p.frame(reply.format(id=rid)))
        self.release.wait(5)
        s.close()


def test_handshake_step_decodes_frame_and_quits_on_close():
    png = _png()
    link = BizHawkLink(port=0, frame_reader=lambda n: png[:n], timeout_s=5)
    lua = ScriptedLua(link.port, [f"OK {{id}} 4 0 0 {len(png)}", "VAL {id} bye"])
    lua.release.set()
    lua.start()
    hello = link.accept(timeout_s=5)
    assert hello.player == 2
    frame, reply = link.step(ControllerCommand(2, {"A": True}, {"X Axis": -64}), repeat=4)
    assert frame.pixels.shape == (24, 32, 3)
    assert frame.pixels[0, 0].tolist() == [200, 0, 0]
    assert reply.emu_frame == 4
    link.close()
    lua.join(5)
    assert lua.received[0] == "STEP 1 1 -64 0 4 1"
    assert lua.received[1].startswith("QUIT 2")


def test_link_refuses_command_for_other_player():
    link = BizHawkLink(port=0, frame_reader=lambda n: b"", timeout_s=5)
    lua = ScriptedLua(link.port, [None])
    lua.start()
    link.accept(timeout_s=5)
    with pytest.raises(LinkError, match="P1"):
        link.step(ControllerCommand(1, {"A": True}), repeat=1)
    lua.release.set()
    link.timeout_s = 0.5
    link.close()
    lua.join(5)
    assert lua.received == ["QUIT 1"]


def test_timeout_is_reported_not_hidden():
    link = BizHawkLink(port=0, frame_reader=lambda n: b"", timeout_s=0.3)
    lua = ScriptedLua(link.port, [None])
    lua.start()
    link.accept(timeout_s=5)
    with pytest.raises(LinkError, match="timeout"):
        link.ping()
    assert link.stats.timeouts == 1
    lua.release.set()
    link._listener.close()


def test_quiet_config_sets_flag_and_version_and_keeps_other_settings(tmp_path):
    from rainbow_gradient.bridge.launcher import quiet_config

    emu = tmp_path / "BizHawk-2.11.1" / "EmuHawk.exe"
    target = tmp_path / "cfg.ini"
    target.write_text('{"SoundVolume": 40}', encoding="utf-8")
    assert quiet_config(emu, target) == target
    data = json.loads(target.read_text(encoding="utf-8"))
    assert data == {
        "SoundVolume": 40,
        "LastWrittenFrom": "2.11.1",
        "SkipSuperuserPrivsCheck": True,
        "SoundEnabled": False,
    }
    assert quiet_config(tmp_path / "unversioned" / "EmuHawk.exe", tmp_path / "x.ini") is None


def test_listener_binds_loopback_only():
    link = BizHawkLink(port=0)
    assert link._listener.getsockname()[0] == "127.0.0.1"
    link._listener.close()


@pytest.mark.skipif(sys.platform != "win32", reason="memória nomeada do Windows")
def test_named_memory_reads_what_another_mapping_wrote():
    name = f"gd-test-{uuid.uuid4().hex[:8]}"
    payload = _png()
    with mmap.mmap(-1, len(payload), tagname=name) as writer:
        writer[:] = payload
        assert NamedMemory(name).read(len(payload)) == payload
