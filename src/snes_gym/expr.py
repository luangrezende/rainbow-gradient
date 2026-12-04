"""Expressões curtas sobre os sinais lidos da RAM, como `(lap - 128) * 30 + checkpoint` ou `surface == 84`.

A definição do jogo é editada pelo usuário e roda dentro do treino, então a árvore é interpretada aqui (sem `eval`):
só números, sinais, aritmética, comparação, lógica, bits, `x if c else y` e abs/min/max.
"""

from __future__ import annotations

import ast
import operator
from collections.abc import Callable, Mapping
from typing import Any

_BINARY: dict[type, Callable[[Any, Any], Any]] = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod,
    ast.BitAnd: lambda a, b: int(a) & int(b),
    ast.BitOr: lambda a, b: int(a) | int(b),
    ast.BitXor: lambda a, b: int(a) ^ int(b),
    ast.LShift: lambda a, b: int(a) << int(b),
    ast.RShift: lambda a, b: int(a) >> int(b),
}
_UNARY: dict[type, Callable[[Any], Any]] = {
    ast.USub: operator.neg,
    ast.UAdd: operator.pos,
    ast.Not: operator.not_,
    ast.Invert: lambda a: ~int(a),
}
_COMPARE: dict[type, Callable[[Any, Any], bool]] = {
    ast.Eq: operator.eq,
    ast.NotEq: operator.ne,
    ast.Lt: operator.lt,
    ast.LtE: operator.le,
    ast.Gt: operator.gt,
    ast.GtE: operator.ge,
    ast.In: lambda a, b: a in b,
    ast.NotIn: lambda a, b: a not in b,
}
_FUNCTIONS: dict[str, Callable[..., Any]] = {"abs": abs, "min": min, "max": max}


class ExpressionError(ValueError):
    pass


def _check(node: ast.AST, source: str, names: set[str]) -> None:
    match node:
        case ast.Constant(value=v) if isinstance(v, int | float):
            pass
        case ast.Name(id=name):
            names.add(name)
        case ast.BinOp(left=a, op=op, right=b) if type(op) in _BINARY:
            _check(a, source, names)
            _check(b, source, names)
        case ast.UnaryOp(op=op, operand=a) if type(op) in _UNARY:
            _check(a, source, names)
        case ast.BoolOp(values=values):
            for v in values:
                _check(v, source, names)
        case ast.Compare(left=a, ops=ops, comparators=rest) if all(type(o) in _COMPARE for o in ops):
            for v in (a, *rest):
                _check(v, source, names)
        case ast.Tuple(elts=items) | ast.List(elts=items):
            for v in items:
                _check(v, source, names)
        case ast.IfExp(test=t, body=a, orelse=b):
            for v in (t, a, b):
                _check(v, source, names)
        case ast.Call(func=ast.Name(id=fn), args=args, keywords=[]) if fn in _FUNCTIONS:
            for v in args:
                _check(v, source, names)
        case _:
            raise ExpressionError(f"'{source}': {type(node).__name__} não é permitido")


def _run(node: ast.AST, values: Mapping[str, float]) -> Any:
    match node:
        case ast.Constant(value=v):
            return v
        case ast.Name(id=name):
            if name not in values:
                raise ExpressionError(f"sinal sem valor: {name}")
            return values[name]
        case ast.BinOp(left=a, op=op, right=b):
            return _BINARY[type(op)](_run(a, values), _run(b, values))
        case ast.UnaryOp(op=op, operand=a):
            return _UNARY[type(op)](_run(a, values))
        case ast.BoolOp(op=ast.And(), values=items):
            return all(_run(v, values) for v in items)
        case ast.BoolOp(values=items):
            return any(_run(v, values) for v in items)
        case ast.Compare(left=a, ops=ops, comparators=rest):
            left = _run(a, values)
            for op, item in zip(ops, rest, strict=True):
                right = _run(item, values)
                if not _COMPARE[type(op)](left, right):
                    return False
                left = right
            return True
        case ast.Tuple(elts=items) | ast.List(elts=items):
            return tuple(_run(v, values) for v in items)
        case ast.IfExp(test=t, body=a, orelse=b):
            return _run(a, values) if _run(t, values) else _run(b, values)
        case ast.Call(func=ast.Name(id=fn), args=args):
            return _FUNCTIONS[fn](*(_run(v, values) for v in args))
    raise ExpressionError(f"nó inesperado: {type(node).__name__}")


class Expr:
    def __init__(self, source: str) -> None:
        self.source = source.strip()
        if not self.source:
            raise ExpressionError("expressão vazia")
        try:
            tree = ast.parse(self.source, mode="eval")
        except SyntaxError as exc:
            raise ExpressionError(f"'{self.source}': {exc.msg}") from exc
        names: set[str] = set()
        _check(tree.body, self.source, names)
        self.names = frozenset(names)
        self._body = tree.body

    def check_names(self, known: set[str]) -> None:
        missing = sorted(self.names - known)
        if missing:
            raise ExpressionError(f"'{self.source}': sinal desconhecido {', '.join(missing)}")

    def __call__(self, values: Mapping[str, float]) -> float:
        try:
            return float(_run(self._body, values))
        except ZeroDivisionError:
            return 0.0
        except TypeError as exc:
            raise ExpressionError(f"'{self.source}': {exc}") from exc
