import io
import json

import numpy as np

from snes_gym.bridge.link import Frame
from snes_gym.worker import PROTOCOL_VERSION, RttWindow, Throttle, WorkerChannel, frame_message


def test_channel_writes_versioned_json_lines():
    out = io.StringIO()
    WorkerChannel(out=out, inp=io.StringIO()).emit({"type": "status"})
    assert json.loads(out.getvalue()) == {"v": PROTOCOL_VERSION, "type": "status"}


def test_channel_queues_commands_until_stop():
    ch = WorkerChannel(out=io.StringIO(), inp=io.StringIO("save a.State\n\nload a.State\nstop\nignorado\n"))
    ch._watch_input()
    assert ch.stop.is_set()
    assert [ch.next_command(), ch.next_command(), ch.next_command()] == ["save a.State", "load a.State", None]


def test_throttle_limits_rate_but_force_passes():
    now = [0.0]
    t = Throttle(10, clock=lambda: now[0])
    assert t.ready()
    now[0] = 0.05
    assert not t.ready()
    assert t.ready(force=True)
    now[0] = 0.2
    assert t.ready()


def test_frame_message_has_raw_and_network_images():
    frame = Frame(np.zeros((224, 256, 3), np.uint8), 10, False)
    obs = np.zeros((4, 48, 96), np.uint8)
    rtt = RttWindow()
    rtt.add(2.0)
    msg = frame_message(frame, obs, True, 5, rtt)
    assert msg["raw_size"] == [256, 224] and msg["net_shape"] == [4, 48, 96]
    assert msg["raw_png"] and msg["net_png"] and msg["rtt_ms_p50"] == 2.0
