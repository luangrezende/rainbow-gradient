from snes_gym.cli import build_parser
from snes_gym.cli.session import supervise


class FakeProcess:
    def __init__(self, exits_after=None):
        self.code = None
        self.polls = 0
        self.exits_after = exits_after
        self.terminated = False

    def poll(self):
        self.polls += 1
        if self.exits_after is not None and self.polls >= self.exits_after:
            self.code = 1
        return self.code

    def terminate(self):
        self.terminated = True
        self.code = 0

    def kill(self):
        self.code = -9

    def wait(self, timeout=None):
        return self.code


class Script:
    """Processos que o supervisor abre, em ordem, e ações por passo de espera (criar arquivos de controle)."""

    def __init__(self, control, processes, actions):
        self.control, self.processes, self.actions = control, list(processes), actions
        self.spawned, self.sleeps, self.now = [], [], 0.0

    def spawn(self, command):
        self.spawned.append(self.processes.pop(0))
        return self.spawned[-1]

    def sleep(self, seconds):
        self.sleeps.append(seconds)
        self.now += seconds
        action = self.actions.get(len(self.sleeps))
        if action:
            (self.control / action).touch()

    def clock(self):
        return self.now


def _run(tmp_path, processes, actions):
    script = Script(tmp_path, processes, actions)
    code = supervise(
        ["live"], tmp_path, spawn=script.spawn, sleep=script.sleep, clock=script.clock, log=lambda _m: None
    )
    return code, script


def test_restart_file_swaps_the_worker_without_ending_the_session(tmp_path):
    first, second = FakeProcess(), FakeProcess()
    code, script = _run(tmp_path, [first, second], {2: "restart", 4: "stop"})

    assert code == 0
    assert script.spawned == [first, second]
    assert first.terminated and second.terminated
    assert not (tmp_path / "restart").exists() and not (tmp_path / "stop").exists()


def test_worker_that_exits_is_opened_again(tmp_path):
    crashed, again = FakeProcess(exits_after=2), FakeProcess()
    code, script = _run(tmp_path, [crashed, again], {3: "stop"})

    assert code == 0 and script.spawned == [crashed, again]
    assert not crashed.terminated


def test_worker_that_falls_after_running_a_while_is_opened_again_without_waiting(tmp_path):
    crashed, again = FakeProcess(exits_after=80), FakeProcess()
    code, script = _run(tmp_path, [crashed, again], {81: "stop"})

    assert code == 0 and script.spawned == [crashed, again]
    assert set(script.sleeps) == {0.5}


def test_worker_that_keeps_failing_at_once_waits_longer_each_time(tmp_path):
    processes = [FakeProcess(exits_after=1) for _ in range(4)] + [FakeProcess()]
    code, script = _run(tmp_path, processes, {5: "stop"})

    assert code == 0
    assert script.sleeps[:4] == [1.0, 2.0, 4.0, 8.0]


def test_leftover_control_files_from_a_previous_session_are_ignored(tmp_path):
    (tmp_path / "stop").touch()
    (tmp_path / "restart").touch()
    only = FakeProcess()
    code, script = _run(tmp_path, [only], {1: "stop"})

    assert code == 0 and script.spawned == [only]


def test_live_session_passes_the_live_arguments_through():
    args = build_parser().parse_args(["live-session", "dkc", "--force", "--model", "best"])

    assert args.game == "dkc"
    assert args.live_args == ["--force", "--model", "best"]
