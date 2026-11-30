import json

from rainbow_gradient.cli import EXIT_BLOCKED, EXIT_OK, main

from .test_rom import _synthetic_z64


def test_doctor_reports_blocked_without_emulator(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("RAINBOW_GRADIENT_HOME", str(tmp_path))
    assert main(["--json", "doctor"]) == EXIT_BLOCKED
    out = json.loads(capsys.readouterr().out)
    assert out["integração"] == "BLOCKED"


def test_capture_test_is_blocked_not_faked(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("RAINBOW_GRADIENT_HOME", str(tmp_path))
    assert main(["--json", "capture", "test"]) == EXIT_BLOCKED
    assert json.loads(capsys.readouterr().out)["status"] == "BLOCKED"


def test_doctor_blocks_integration_when_rom_is_not_n64(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("RAINBOW_GRADIENT_HOME", str(tmp_path / "home"))
    emu = tmp_path / "EmuHawk.exe"
    emu.write_bytes(b"x")
    snes = tmp_path / "game.sfc"
    snes.write_bytes(b"\x00" * 0x8000)
    assert main(["config", "set", "--emuhawk", str(emu), "--rom", str(snes)]) == EXIT_OK
    capsys.readouterr()
    assert main(["--json", "doctor"]) == EXIT_BLOCKED
    out = json.loads(capsys.readouterr().out)
    assert out["rom"].startswith("BLOCKED") and "adaptador" in out["rom"]
    assert out["integração"] == "BLOCKED"


def test_preview_without_emulator_emits_versioned_error_line(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("RAINBOW_GRADIENT_HOME", str(tmp_path))
    assert main(["preview"]) == EXIT_BLOCKED
    msg = json.loads(capsys.readouterr().out.strip())
    assert msg["v"] == 1 and msg["type"] == "error" and "EmuHawk" in msg["message"]


def test_config_and_validate_synthetic_rom(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("RAINBOW_GRADIENT_HOME", str(tmp_path / "home"))
    rom = tmp_path / "fixture.z64"
    rom.write_bytes(_synthetic_z64())
    assert main(["config", "set", "--rom", str(rom)]) == EXIT_OK
    capsys.readouterr()
    assert main(["--json", "game", "validate"]) == EXIT_OK
    out = json.loads(capsys.readouterr().out)
    assert out["status"] == "PASS" and out["region"] == "USA"
