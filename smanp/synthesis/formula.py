"""v1 formula synthesis: combine leaf subnet alternative scores by host weights."""

from __future__ import annotations

import re
from typing import Any


class FormulaError(ValueError):
    """Invalid synthesis formula or evaluation failure."""


_TOKEN_RE = re.compile(
    r"""
    \s*(?:
        (?P<number>\d+(?:\.\d*)?(?:[eE][+-]?\d+)?) |
        (?P<ident>[A-Za-z0-9_.]+) |
        (?P<op>[+\-*/()])
    )
    """,
    re.VERBOSE,
)

_EPS = 1e-15


def tokenize_expression(expression: str) -> list[tuple[str, str]]:
    pos = 0
    tokens: list[tuple[str, str]] = []
    while pos < len(expression):
        m = _TOKEN_RE.match(expression, pos)
        if not m:
            raise FormulaError(f"Unexpected character in formula at {pos}: {expression[pos:]!r}")
        pos = m.end()
        for kind, value in m.groupdict().items():
            if value is not None:
                tokens.append((kind, value))
                break
    return tokens


class _Parser:
    def __init__(self, tokens: list[tuple[str, str]], variables: dict[str, float]) -> None:
        self.tokens = tokens
        self.pos = 0
        self.variables = variables

    def peek(self) -> tuple[str, str] | None:
        if self.pos >= len(self.tokens):
            return None
        return self.tokens[self.pos]

    def take(self, expected: str | None = None) -> tuple[str, str]:
        tok = self.peek()
        if tok is None:
            raise FormulaError("Unexpected end of formula")
        if expected is not None and tok[1] != expected and not (
            expected == "op" and tok[0] == "op"
        ):
            if expected in "+-*/()" and tok[1] != expected:
                raise FormulaError(f"Expected {expected!r}, got {tok[1]!r}")
        self.pos += 1
        return tok

    def parse(self) -> float:
        value = self.parse_expr()
        if self.peek() is not None:
            raise FormulaError(f"Trailing tokens in formula: {self.peek()!r}")
        return value

    def parse_expr(self) -> float:
        value = self.parse_term()
        while True:
            tok = self.peek()
            if tok is None or tok[0] != "op" or tok[1] not in "+-":
                return value
            op = self.take()[1]
            rhs = self.parse_term()
            value = value + rhs if op == "+" else value - rhs

    def parse_term(self) -> float:
        value = self.parse_factor()
        while True:
            tok = self.peek()
            if tok is None or tok[0] != "op" or tok[1] not in "*/":
                return value
            op = self.take()[1]
            rhs = self.parse_factor()
            if op == "*":
                value *= rhs
            else:
                if abs(rhs) < _EPS:
                    raise FormulaError("Division by zero in formula")
                value /= rhs

    def parse_factor(self) -> float:
        tok = self.peek()
        if tok is None:
            raise FormulaError("Unexpected end of formula")
        if tok[0] == "op" and tok[1] == "+":
            self.take()
            return self.parse_factor()
        if tok[0] == "op" and tok[1] == "-":
            self.take()
            return -self.parse_factor()
        if tok[0] == "op" and tok[1] == "(":
            self.take()
            value = self.parse_expr()
            closing = self.take()
            if closing[1] != ")":
                raise FormulaError("Expected ')'")
            return value
        if tok[0] == "number":
            self.take()
            return float(tok[1])
        if tok[0] == "ident":
            self.take()
            return float(self.variables.get(tok[1], 0.0))
        raise FormulaError(f"Unexpected token {tok!r}")


def eval_expression(expression: str, variables: dict[str, float]) -> float:
    """Evaluate ``+ - * /`` and parentheses with named variables."""
    expr = expression.strip()
    if not expr:
        raise FormulaError("Empty formula expression")
    return _Parser(tokenize_expression(expr), variables).parse()


def _normalize(scores: dict[str, float]) -> dict[str, float]:
    total = sum(max(0.0, float(v)) for v in scores.values())
    if total <= 0:
        n = len(scores)
        if n == 0:
            return {}
        return {k: 1.0 / n for k in scores}
    return {k: max(0.0, float(v)) / total for k, v in scores.items()}


def _normalize_allowing_negative(scores: dict[str, float]) -> dict[str, float]:
    """Shift so min is 0 when needed, then L1-normalize like Ideal BOCR display."""
    if not scores:
        return {}
    min_v = min(scores.values())
    if min_v < 0:
        scores = {k: v - min_v for k, v in scores.items()}
    return _normalize(scores)


def _invert_score(score: float, *, binding: str, invert_mode: str) -> float:
    """Transform a leaf score for an inverted host (before weighting)."""
    s = float(score)
    if invert_mode == "probabilistic":
        return 1.0 - s
    # normal / signed
    if binding == "power":
        return 1.0 / max(_EPS, abs(s) if s != 0 else _EPS)
    # multiply and raw: additive inverse of the score
    return -s


def bind_host_value(
    score: float,
    weight: float,
    binding: str,
    *,
    inverted: bool = False,
    invert_mode: str = "normal",
) -> float:
    """Apply invert (if any) then host weight for formula combine / custom vars."""
    s = float(score)
    if inverted:
        s = _invert_score(s, binding=binding, invert_mode=invert_mode)
    w = float(weight)
    if binding == "raw":
        return s
    if binding == "multiply":
        return s * w
    if binding == "power":
        base = abs(s) if s < 0 else max(0.0, s)
        return (base + _EPS) ** w
    raise FormulaError(f"Unknown formula binding: {binding}")


def _host_weights(
    host_weights: dict[str, float],
    hosts: list[str],
    *,
    formula_binding: str,
) -> dict[str, float]:
    if formula_binding == "raw":
        return {h: 1.0 for h in hosts}
    weight_mass = sum(max(0.0, float(host_weights.get(h, 0.0))) for h in hosts)
    if weight_mass <= 0:
        return {h: 0.0 for h in hosts}
    return _normalize({h: host_weights.get(h, 0.0) for h in hosts})


def combine_additive(
    host_weights: dict[str, float],
    alt_scores: dict[str, dict[str, float]],
    alt_names: list[str],
    *,
    host_inverted: dict[str, bool] | None = None,
    formula_invert_mode: str = "normal",
) -> dict[str, float]:
    """Σ bound host values (multiply binding + invert flags)."""
    inverted = host_inverted or {}
    hosts = list(alt_scores.keys())
    weights = _host_weights(host_weights, hosts, formula_binding="multiply")
    out = {name: 0.0 for name in alt_names}
    for host, scores in alt_scores.items():
        w = weights.get(host, 0.0)
        for name in alt_names:
            out[name] += bind_host_value(
                float(scores.get(name, 0.0)),
                w,
                "multiply",
                inverted=bool(inverted.get(host, False)),
                invert_mode=formula_invert_mode,
            )
    return _normalize_allowing_negative(out)


def combine_multiplicative(
    host_weights: dict[str, float],
    alt_scores: dict[str, dict[str, float]],
    alt_names: list[str],
    *,
    host_inverted: dict[str, bool] | None = None,
    formula_invert_mode: str = "normal",
) -> dict[str, float]:
    """Π bound host values (power binding + invert flags)."""
    inverted = host_inverted or {}
    hosts = list(alt_scores.keys())
    weights = _host_weights(host_weights, hosts, formula_binding="power")
    out: dict[str, float] = {}
    for name in alt_names:
        product = 1.0
        for host, scores in alt_scores.items():
            w = weights.get(host, 0.0)
            product *= bind_host_value(
                float(scores.get(name, 0.0)),
                w,
                "power",
                inverted=bool(inverted.get(host, False)),
                invert_mode=formula_invert_mode,
            )
        out[name] = product
    return _normalize(out)


def combine_custom(
    expression: str,
    host_weights: dict[str, float],
    alt_scores: dict[str, dict[str, float]],
    alt_names: list[str],
    *,
    formula_binding: str = "multiply",
    host_inverted: dict[str, bool] | None = None,
    formula_invert_mode: str = "normal",
) -> dict[str, float]:
    inverted = host_inverted or {}
    hosts = list(alt_scores.keys())
    weights = _host_weights(host_weights, hosts, formula_binding=formula_binding)
    raw: dict[str, float] = {}
    for name in alt_names:
        variables: dict[str, float] = {}
        for host, scores in alt_scores.items():
            variables[host] = bind_host_value(
                float(scores.get(name, 0.0)),
                weights.get(host, 0.0),
                formula_binding,
                inverted=bool(inverted.get(host, False)),
                invert_mode=formula_invert_mode,
            )
        try:
            raw[name] = float(eval_expression(expression, variables))
        except FormulaError:
            raise
        except Exception as exc:  # noqa: BLE001
            raise FormulaError(str(exc)) from exc
    return _normalize_allowing_negative(raw)


def combine_subnet_scores(
    *,
    formula_kind: str,
    formula_expr: str,
    host_weights: dict[str, float],
    alt_scores: dict[str, dict[str, float]],
    alt_names: list[str],
    formula_binding: str = "multiply",
    host_inverted: dict[str, bool] | None = None,
    formula_invert_mode: str = "normal",
) -> dict[str, float]:
    if not alt_names:
        return {}
    if not alt_scores:
        return {name: 0.0 for name in alt_names}
    if formula_kind == "additive":
        return combine_additive(
            host_weights,
            alt_scores,
            alt_names,
            host_inverted=host_inverted,
            formula_invert_mode=formula_invert_mode,
        )
    if formula_kind == "multiplicative":
        return combine_multiplicative(
            host_weights,
            alt_scores,
            alt_names,
            host_inverted=host_inverted,
            formula_invert_mode=formula_invert_mode,
        )
    if formula_kind == "custom":
        return combine_custom(
            formula_expr,
            host_weights,
            alt_scores,
            alt_names,
            formula_binding=formula_binding,
            host_inverted=host_inverted,
            formula_invert_mode=formula_invert_mode,
        )
    raise FormulaError(f"Unknown formula kind: {formula_kind}")
