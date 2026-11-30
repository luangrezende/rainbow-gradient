import pytest

from rainbow_gradient.bridge import protocol as p


def test_frame_matches_bizhawk_length_prefix():
    assert p.frame("PING 1") == b"6 PING 1"


def test_decoder_handles_fragmented_and_coalesced_stream():
    d = p.FrameDecoder()
    wire = p.frame("OK 1 10 0 0 1234") + p.frame("VAL 2 bye")
    assert d.feed(wire[:3]) == []
    assert d.feed(wire[3:20]) == ["OK 1 10 0 0 1234"]
    assert d.feed(wire[20:]) == ["VAL 2 bye"]


def test_decoder_rejects_garbage_prefix():
    with pytest.raises(p.ProtocolError):
        p.FrameDecoder().feed(b"abc def")


def test_buttons_roundtrip_and_unknown_button():
    mask = p.encode_buttons({"A": True, "R": True, "B": False})
    decoded = p.decode_buttons(mask)
    assert decoded["A"] and decoded["R"] and not decoded["B"]
    with pytest.raises(p.ProtocolError):
        p.encode_buttons({"Turbo": True})


def test_step_command_validates_axis_and_repeat():
    assert p.step_command(7, 1, -128, 127, 4, True) == "STEP 7 1 -128 127 4 1"
    with pytest.raises(p.ProtocolError):
        p.step_command(1, 0, 128, 0, 1, True)
    with pytest.raises(p.ProtocolError):
        p.step_command(1, 0, 0, 0, 0, True)


def test_parse_replies_and_correlation():
    r = p.parse_reply("OK 5 120 1 3 999", 5)
    assert isinstance(r, p.StepReply) and r.lagged and r.shot_bytes == 999
    i = p.parse_reply("IN 6 121 0 500 129 -40 0", 6)
    assert isinstance(i, p.InputReply) and i.x == -40
    with pytest.raises(p.ProtocolError, match="esperava 9"):
        p.parse_reply("OK 5 120 1 3 999", 9)
    with pytest.raises(p.ProtocolError, match="recusou"):
        p.parse_reply("ERR 5 STEP inválido", 5)


def test_hello_version_check():
    h = p.parse_hello("HELLO 1 2 N64 ABCDEF 0")
    assert h.player == 2 and h.system_id == "N64"
    with pytest.raises(p.ProtocolError):
        p.parse_hello("HELLO 99 2 N64 ABCDEF 0")
