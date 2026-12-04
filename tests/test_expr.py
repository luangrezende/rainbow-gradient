import pytest

from snes_gym.expr import Expr, ExpressionError


def test_arithmetic_comparison_and_logic():
    assert Expr("(lap - 128) * 30 + checkpoint")({"lap": 129, "checkpoint": 2}) == 32
    assert Expr("surface == 84")({"surface": 84}) == 1.0
    assert Expr("a in (1, 2) and not b")({"a": 2, "b": 0}) == 1.0
    assert Expr("flags & 4")({"flags": 6}) == 4.0
    assert Expr("max(a, 3) if a > 0 else -1")({"a": 1}) == 3.0
    assert Expr("1 < x < 5")({"x": 7}) == 0.0
    assert Expr("a / b")({"a": 1, "b": 0}) == 0.0


@pytest.mark.parametrize(
    "source",
    ["__import__('os')", "x.attr", "x[0]", "open('f')", "'texto'", "lambda: 1", "[i for i in x]", "x = 1"],
)
def test_rejects_anything_outside_the_small_language(source):
    with pytest.raises(ExpressionError):
        Expr(source)


def test_reports_unknown_names():
    e = Expr("lap + speed")
    assert e.names == {"lap", "speed"}
    with pytest.raises(ExpressionError, match="speed"):
        e.check_names({"lap"})
