import pytest

from snes_gym import game as g

from .conftest import PRESETS, make_game, preset


def test_smk_preset_parses_with_the_verified_layout():
    game = g.parse(preset("super-mario-kart.json"))
    assert game.viewport.as_list() == [0, 0, 1, 0.5]
    assert game.perception.shape == (4, 48, 96)
    assert len(game.actions) == 9
    assert game.buttons(0) == {b: b in ("Left", "B") for b in g.SNES_BUTTONS}
    assert {s.name for s in game.signals} == {"checkpoint", "lap", "surface", "speed"}
    assert game.signals[0].address == 0x10C0
    assert game.versus is not None and game.versus.player == 2


@pytest.mark.parametrize("name", [p.name for p in sorted(PRESETS.glob("*.json"))])
def test_every_preset_parses(name):
    g.parse(preset(name))


@pytest.mark.parametrize(
    ("overrides", "message"),
    [
        ({"id": "Com Espaço"}, "id"),
        ({"actions": [{"name": "x", "buttons": ["Z"]}]}, "botão desconhecido"),
        ({"signals": [{"name": "x", "address": 1}, {"name": "x", "address": 2}]}, "repetido"),
        ({"signals": [{"name": "x", "address": 1, "kind": "f64"}]}, "tipo"),
        ({"rewards": [{"id": "r", "kind": "step", "when": "y > 1", "weight": 1}]}, "desconhecido"),
        ({"rewards": [{"id": "r", "kind": "magic", "weight": 1}]}, "tipo"),
        ({"progress": {}, "rewards": [{"id": "r", "kind": "milestone", "weight": 1}]}, "progresso"),
        ({"end": [{"when": "lives == 0", "outcome": "boom"}]}, "outcome"),
        ({"viewport": [0, 0, 1.2, 1]}, "viewport"),
        ({"perception": {"width": 4}}, "resolução"),
    ],
)
def test_invalid_definitions_are_refused_with_the_reason(overrides, message):
    with pytest.raises(g.GameError, match=message):
        make_game(**overrides)


def test_derived_signal_can_use_earlier_signals_only():
    game = make_game(signals=[{"name": "x", "address": 1}, {"name": "half", "expr": "x / 2"}])
    assert game.signals[1].expr == "x / 2"
    with pytest.raises(g.GameError):
        make_game(signals=[{"name": "half", "expr": "x / 2"}, {"name": "x", "address": 1}])


def test_check_lists_what_is_missing_to_train(tmp_path):
    game = make_game(rom=str(tmp_path / "nada.sfc"))
    problems = game.check()
    assert any("ROM" in p for p in problems)
    assert any("largada ausente" in p for p in problems)


def test_load_reports_broken_json(tmp_path):
    path = tmp_path / "game.json"
    path.write_text("{ quebrado", encoding="utf-8")
    with pytest.raises(g.GameError, match="JSON inválido"):
        g.load(path)


PERSONAS = [
    {
        "id": "cacador",
        "label": "Caçador",
        "role": "start",
        "weights": {"progress": 3},
        "color": "#ff5a64",
    }
]


def test_persona_is_read_with_its_role_and_reward_multipliers_and_adds_a_plane_to_the_network_input():
    game = make_game(personas=PERSONAS, campaign={"roles": ["cacador", "furthest"]})
    hunter = game.persona("cacador")
    assert hunter is not None and hunter.role == "start" and hunter.label == "Caçador"
    assert hunter.color == "#ff5a64"
    assert hunter.multiplier("progress") == 3 and hunter.multiplier("outra") == 1
    frames, height, width = game.perception.shape
    assert game.obs_shape == (frames + 1, height, width)


@pytest.mark.parametrize(
    ("persona", "message"),
    [
        ({"id": "mix"}, "papéis"),
        ({"id": "Grande"}, "minúsculas"),
        ({"id": "c", "role": "voar"}, "role"),
        ({"id": "c", "weights": {"nao_existe": 2}}, "ids de recompensa"),
        ({"id": "c", "weights": {"progress": -1}}, "negativo"),
        ({"id": "c", "color": "vermelho"}, "color"),
    ],
)
def test_persona_is_validated(persona, message):
    with pytest.raises(g.GameError, match=message):
        make_game(personas=[persona])


def test_role_that_is_neither_a_role_nor_a_persona_is_refused():
    with pytest.raises(g.GameError, match="roles"):
        make_game(personas=PERSONAS, campaign={"roles": ["cacador", "voar"]})
