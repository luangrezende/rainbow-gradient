import json

from snes_gym.cli import main
from snes_gym.cli.setup import slug
from snes_gym.paths import game_dir

from .conftest import PRESETS


def _rom(tmp_path, content=b"rom"):
    path = tmp_path / "jogo.sfc"
    path.write_bytes(content)
    return path


def test_game_new_creates_a_definition_with_the_rom_hash(tmp_path, capsys):
    rom = _rom(tmp_path)
    assert main(["--json", "game", "new", "--name", "Donkey Kong Country", "--rom", str(rom)]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["id"] == "donkey-kong-country"
    raw = json.loads((game_dir("donkey-kong-country") / "game.json").read_text(encoding="utf-8"))
    assert raw["rom"] == str(rom.resolve()) and len(raw["rom_sha1"]) == 40
    assert (game_dir("donkey-kong-country") / "states").is_dir()


def test_game_new_does_not_overwrite_without_force(tmp_path, capsys):
    rom = _rom(tmp_path)
    main(["game", "new", "--name", "X", "--rom", str(rom)])
    capsys.readouterr()
    assert main(["--json", "game", "new", "--name", "X", "--rom", str(rom)]) == 1
    assert "já existe" in json.loads(capsys.readouterr().out)["reason"]


def test_import_refuses_a_rom_other_than_the_verified_one(tmp_path, capsys):
    rom = _rom(tmp_path, b"outra rom")
    code = main(["--json", "game", "import", str(PRESETS / "super-mario-kart.json"), "--rom", str(rom)])
    assert code == 1
    assert "SHA-1" in json.loads(capsys.readouterr().out)["reason"]


def test_check_reports_what_is_missing(tmp_path, capsys):
    main(["game", "new", "--name", "X", "--rom", str(_rom(tmp_path))])
    capsys.readouterr()
    assert main(["--json", "game", "check", "x"]) == 3
    problems = json.loads(capsys.readouterr().out)["problems"]
    assert any("largada" in p for p in problems)


def test_missing_game_is_a_clean_failure(capsys):
    assert main(["--json", "rival", "nao-existe"]) == 1
    assert "não existe" in json.loads(capsys.readouterr().out)["reason"]


def test_slug():
    assert slug("Super Mário World!") == "super-mario-world"
    assert slug("***") == "jogo"
