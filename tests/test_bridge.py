"""Lado Python da ponte contra um par TCP roteirizado. Não é o EmuHawk: a integração real fica em test_emulator."""

import json
import socket
import threading

import cv2
import numpy as np
import pytest

from snes_gym.bridge import protocol as p
from snes_gym.bridge.link import BizHawkLink, LinkError


def _png(h=24, w=32):
    img = np.zeros((h, w, 3), np.uint8)
    img[:, :, 2] = 200
    return cv2.imencode(".png", img)[1].tobytes()


class ScriptedLua(threading.Thread):
    def __init__(self, port, replies, hello="HELLO 2 1 SNES ABC 0"):
        super().__init__(daemon=True)
        self.port, self.replies, self.hello = port, replies, hello
        self.received: list[str] = []

    def run(self):
        s = socket.create_connection(("127.0.0.1", self.port), timeout=5)
        dec = p.FrameDecoder()
        s.sendall(p.frame(self.hello))
        for reply in self.replies:
            msgs: list[str] = []
            while not msgs:
                msgs = dec.feed(s.recv(4096))
            self.received.extend(msgs)
            s.sendall(p.frame(reply.format(id=msgs[0].split(" ")[1])))
        s.close()


def _connect(replies, **kw):
    png = _png()
    link = BizHawkLink(frame_reader=lambda n: png[:n], timeout_s=5)
    lua = ScriptedLua(link.port, [r.replace("{size}", str(len(png))) for r in replies], **kw)
    lua.start()
    link.accept(timeout_s=5)
    return link, lua


def test_step_sends_the_snes_mask_and_decodes_the_frame():
    link, lua = _connect(["OK {id} 4 0 {size}", "VAL {id} bye"])
    frame = link.step({"Right": True, "B": True}, repeat=4)
    assert frame.pixels.shape == (24, 32, 3) and frame.pixels[0, 0].tolist() == [200, 0, 0]
    assert frame.emu_frame == 4
    link.close()
    lua.join(5)
    mask = (1 << p.SNES_BUTTONS.index("Right")) | (1 << p.SNES_BUTTONS.index("B"))
    assert lua.received[0] == f"STEP 1 {mask} 4 1"
    assert lua.received[1].startswith("QUIT")


def test_read_memory_batches_fields_in_one_request():
    link, lua = _connect(["VAL {id} 3 129 -1", "VAL {id} bye"])
    assert link.read_memory([("WRAM", 0x10C0, "u8"), ("WRAM", 0x10C1, "u8"), ("WRAM", 2, "s8")]) == [
        3,
        129,
        -1,
    ]
    link.close()
    lua.join(5)
    assert lua.received[0] == "READ 1 WRAM:4288:u8 WRAM:4289:u8 WRAM:2:s8"


def test_lua_error_becomes_protocol_error():
    link, _ = _connect(["ERR {id} savestate não carregou", "VAL {id} bye"])
    with pytest.raises(p.ProtocolError, match="savestate"):
        link.load_state("x.State")
    link.close()


def test_old_lua_protocol_is_refused():
    png = _png()
    link = BizHawkLink(frame_reader=lambda n: png[:n], timeout_s=5)
    ScriptedLua(link.port, [], hello="HELLO 1 1 SNES ABC 0").start()
    with pytest.raises(p.ProtocolError, match="versão"):
        link.accept(timeout_s=5)
    link.close()


def test_savestate_path_with_space_is_refused_before_sending():
    link, _ = _connect(["VAL {id} bye"])
    with pytest.raises(LinkError, match="espaço"):
        link.save_state("C:/com espaço/x.State")
    link.close()


def test_decoder_handles_fragmented_and_grouped_messages():
    dec = p.FrameDecoder()
    data = p.frame("OK 1 2 0 3") + p.frame("VAL 2 x")
    assert dec.feed(data[:3]) == []
    assert dec.feed(data[3:]) == ["OK 1 2 0 3", "VAL 2 x"]
    with pytest.raises(p.ProtocolError):
        p.FrameDecoder().feed(b"abc def")


def test_unknown_button_is_refused():
    with pytest.raises(p.ProtocolError):
        p.encode_buttons({"Z": True})


def test_emuhawk_config_starts_every_instance_at_normal_speed(tmp_path):
    from snes_gym.bridge.launcher import emuhawk_config

    emuhawk = tmp_path / "BizHawk-2.11.1" / "EmuHawk.exe"
    target = tmp_path / "emuhawk.ini"
    target.write_text(json.dumps({"SpeedPercent": 800, "Unthrottled": True, "Outro": 1}), encoding="utf-8")

    emuhawk_config(emuhawk, target, sound=True)

    data = json.loads(target.read_text(encoding="utf-8"))
    assert (data["SpeedPercent"], data["Unthrottled"], data["SoundEnabled"], data["Outro"]) == (
        100,
        False,
        True,
        1,
    )


class _DroppedConnection:
    def recv(self, _size):
        raise ConnectionResetError(10054, "conexão anulada pelo host remoto")

    def sendall(self, _data):
        raise ConnectionResetError(10054, "conexão anulada pelo host remoto")


@pytest.mark.parametrize("fail_on", ["send", "receive"])
def test_emulator_that_dies_mid_request_becomes_a_link_error_the_training_can_recover(fail_on):
    link, lua = _connect([])
    lua.join(5)
    dropped = _DroppedConnection()
    if fail_on == "receive":
        dropped.sendall = lambda _data: None
    link._conn = dropped
    with pytest.raises(LinkError, match="caiu"):
        link.step({"Right": True})


def test_hidden_emulator_keeps_minimizing_windows_that_open_after_the_connection(monkeypatch):
    from snes_gym.bridge import launcher

    shown = iter([0, 0, 1, 0, 1])
    calls = []

    def fake(pid):
        calls.append(pid)
        return next(shown, 0)

    monkeypatch.setattr(launcher, "minimize_windows", fake)
    launcher.keep_minimized(42, seconds=0.2, poll_s=0.01).join(timeout=5)
    assert len(calls) >= 5 and set(calls) == {42}
