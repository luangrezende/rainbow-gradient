import io
import json

import pytest

from rainbow_gradient.games.catalog import preview_profile, profile_for_system
from rainbow_gradient.runtime.worker import PROTOCOL_VERSION, RttWindow, Throttle, WorkerChannel


def test_channel_writes_one_versioned_json_line_per_message():
    out = io.StringIO()
    channel = WorkerChannel(out=out, inp=io.StringIO())
    channel.emit({"type": "status", "state": "starting"})
    channel.error("falhou")
    lines = [json.loads(line) for line in out.getvalue().splitlines()]
    assert [m["v"] for m in lines] == [PROTOCOL_VERSION, PROTOCOL_VERSION]
    assert lines[1] == {"v": PROTOCOL_VERSION, "type": "error", "message": "falhou"}


@pytest.mark.parametrize("stdin", ["stop\n", "", "ruído\nstop\nresto\n"])
def test_channel_stops_on_stop_line_or_end_of_input(stdin):
    channel = WorkerChannel(out=io.StringIO(), inp=io.StringIO(stdin))
    channel.listen_for_stop()
    assert channel.stop.wait(2)


def test_throttle_limits_rate_but_lets_forced_messages_through():
    now = [0.0]
    throttle = Throttle(fps=10, clock=lambda: now[0])
    assert throttle.ready()
    now[0] = 0.05
    assert not throttle.ready()
    assert throttle.ready(force=True)
    now[0] = 0.16
    assert throttle.ready()


def test_catalog_maps_system_to_adapter_and_training_perception():
    smk = profile_for_system("SNES")
    assert smk.name == "Super Mario Kart"
    assert smk.perception.shape == (4, 48, 96)
    assert profile_for_system("N64").name == "Mario Kart 64"
    with pytest.raises(ValueError):
        profile_for_system("NES")
    assert preview_profile("NULL").name == "Mario Kart 64"


def test_rtt_window_reports_median_and_p95_of_recent_steps_only():
    rtt = RttWindow(size=4)
    assert rtt.summary() == (0.0, 0.0)
    for value in (100.0, 1.0, 2.0, 3.0, 4.0):
        rtt.add(value)
    assert rtt.summary() == (2.5, 4.0)
