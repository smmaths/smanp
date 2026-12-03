"""Stepwise limit-matrix calculation with interpreters, combiners, and inversion."""

from __future__ import annotations

import math
import re
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

import numpy as np

from smanp.model.decision import BINDING_MULTIPLY, INVERT_NORMAL
from smanp.model.network import (
    COMBINER_CUSTOM,
    COMBINER_MULTIPLICATIVE,
    COMBINER_TRIVIAL,
)
from smanp.synthesis.formula import _invert_score, bind_host_value

_EPS = 1e-15
_IDENT_RE = re.compile(r"[^0-9A-Za-z_]+")


class StructureError(ValueError):
    """Invalid interpreter / combiner code or evaluation failure."""


def to_identifier(name: str) -> str:
    """Convert a node name to a safe Python identifier."""
    text = _IDENT_RE.sub("_", str(name)).strip("_")
    if not text:
        text = "node"
    if text[0].isdigit():
        text = f"n_{text}"
    return text


def _base_namespace(helper_code: str = "") -> dict[str, Any]:
    ns: dict[str, Any] = {"math": math, "np": np, "__builtins__": __builtins__}
    helper = (helper_code or "").strip()
    if helper:
        try:
            exec(helper, ns)  # noqa: S102 — trusted model files only
        except Exception as exc:  # noqa: BLE001
            raise StructureError(f"helper_code failed: {exc}") from exc
    return ns


def compile_code(src: str, entry: str, *, helper_code: str = "") -> Callable[..., Any]:
    """
    Compile an expression or ``def <entry>(...)`` block into a callable.

    The returned callable accepts ``*args``, optional ``_ctx`` dict (injected into
    the execution namespace), and keyword args. ``def interpret(x)`` functions see
    context variables via their globals, not as unexpected kwargs.
    """
    text = (src or "").strip()
    if not text:
        raise StructureError("Empty structure code")
    base_ns = _base_namespace(helper_code)
    if re.search(rf"^\s*def\s+{re.escape(entry)}\s*\(", text, re.MULTILINE):
        try:
            exec(text, base_ns)  # noqa: S102
        except Exception as exc:  # noqa: BLE001
            raise StructureError(f"Failed to compile {entry}: {exc}") from exc
        fn = base_ns.get(entry)
        if not callable(fn):
            raise StructureError(f"Code did not define callable {entry!r}")

        def _fn(*args: Any, _ctx: dict[str, Any] | None = None, **_kwargs: Any) -> Any:
            if _ctx:
                # Update the function's globals so ``idx``, matrices, etc. resolve.
                fn.__globals__.update(_ctx)
            return fn(*args)

        return _fn

    # Single expression: evaluate with locals = context + explicit kwargs.
    code = compile(text, f"<{entry}>", "eval")

    def _expr(*args: Any, _ctx: dict[str, Any] | None = None, **kwargs: Any) -> Any:
        local = dict(_ctx or {})
        local.update({k: v for k, v in kwargs.items() if k != "_ctx"})
        # Positional: interpret(x) style for expressions that only mention x.
        if args:
            if entry == "interpret":
                local.setdefault("x", args[0])
            elif entry == "combine" and len(args) >= 3:
                local.setdefault("inputs", args[0])
                local.setdefault("raw", args[1])
                local.setdefault("weights", args[2])
        try:
            return eval(code, base_ns, local)  # noqa: S307
        except Exception as exc:  # noqa: BLE001
            raise StructureError(f"{entry} expression failed: {exc}") from exc

    return _expr


def compile_interpreter(
    src: str,
    *,
    helper_code: str = "",
) -> Callable[..., Any]:
    return compile_code(src, "interpret", helper_code=helper_code)


def compile_combiner(
    src: str,
    *,
    helper_code: str = "",
) -> Callable[..., Any]:
    return compile_code(src, "combine", helper_code=helper_code)


@dataclass
class NodeSpec:
    name: str
    inverted: bool = False
    interpreter: str = ""
    combiner: str = COMBINER_TRIVIAL
    combiner_expr: str = ""
    formula_binding: str = BINDING_MULTIPLY
    formula_invert_mode: str = INVERT_NORMAL
    _interp_fn: Callable[..., Any] | None = field(default=None, repr=False)
    _combine_fn: Callable[..., Any] | None = field(default=None, repr=False)

    def ensure_compiled(self, helper_code: str = "") -> None:
        if self.interpreter and self._interp_fn is None:
            self._interp_fn = compile_interpreter(
                self.interpreter, helper_code=helper_code
            )
        if self.combiner == COMBINER_CUSTOM and self.combiner_expr and self._combine_fn is None:
            self._combine_fn = compile_combiner(
                self.combiner_expr, helper_code=helper_code
            )


def needs_stepwise(specs: list[NodeSpec], *, v2_mode: bool) -> bool:
    for spec in specs:
        if spec.interpreter.strip():
            return True
        if spec.combiner != COMBINER_TRIVIAL:
            return True
        if v2_mode and spec.inverted:
            return True
    return False


def _normalize_support(col: np.ndarray, support: np.ndarray) -> np.ndarray:
    """Shift-normalize over rows that were nonzero before inversion; others stay 0."""
    out = col.astype(float, copy=True)
    mask = support.astype(bool)
    if not np.any(mask):
        return np.zeros_like(out)
    vals = out[mask]
    min_v = float(np.min(vals))
    if min_v < 0:
        vals = vals - min_v
        out[mask] = vals
    total = float(np.sum(out[mask]))
    if total <= _EPS:
        out[:] = 0.0
        return out
    out[mask] = out[mask] / total
    out[~mask] = 0.0
    return out


def _normalize_column(col: np.ndarray) -> np.ndarray:
    out = np.asarray(col, dtype=float).copy()
    total = float(np.sum(out))
    if abs(total) <= _EPS:
        return np.zeros_like(out)
    if total < 0 or float(np.min(out)) < 0:
        # Shift so min is 0 when needed, then L1-normalize.
        min_v = float(np.min(out))
        if min_v < 0:
            out = out - min_v
        total = float(np.sum(out))
        if total <= _EPS:
            return np.zeros_like(out)
    return out / total


def _apply_node_interpreter(
    col: np.ndarray,
    spec: NodeSpec,
    ctx: dict[str, Any],
) -> np.ndarray:
    if not spec.interpreter or spec._interp_fn is None:
        return col
    fn = spec._interp_fn
    local_ctx = dict(ctx)
    local_ctx["node"] = spec.name
    try:
        result = fn(col, _ctx=local_ctx, x=col)
    except TypeError:
        # Element-wise fallback for scalar expressions.
        out = np.empty_like(col, dtype=float)
        for i, val in enumerate(col):
            out[i] = float(fn(float(val), _ctx=local_ctx, x=float(val)))
        return out
    except StructureError:
        raise
    except Exception as exc:  # noqa: BLE001
        raise StructureError(f"interpreter on {spec.name!r} failed: {exc}") from exc
    arr = np.asarray(result, dtype=float)
    if arr.shape != col.shape:
        # Scalar returned — broadcast is wrong; treat as element-wise failed.
        out = np.empty_like(col, dtype=float)
        for i, val in enumerate(col):
            out[i] = float(fn(float(val), _ctx=local_ctx, x=float(val)))
        return out
    return arr


def _invert_column(
    col: np.ndarray,
    *,
    binding: str,
    invert_mode: str,
) -> np.ndarray:
    out = np.empty_like(col, dtype=float)
    for i, val in enumerate(col):
        out[i] = _invert_score(float(val), binding=binding, invert_mode=invert_mode)
    return out


def _combine_trivial(
    L: np.ndarray,
    weights: np.ndarray,
    inverted_cols: dict[int, np.ndarray],
) -> np.ndarray:
    n = L.shape[0]
    out = np.zeros(n, dtype=float)
    for k, w in enumerate(weights):
        if abs(w) <= _EPS:
            continue
        src = inverted_cols.get(k, L[:, k])
        out += float(w) * src
    return out


def _combine_multiplicative(
    L: np.ndarray,
    weights: np.ndarray,
    inverted_cols: dict[int, np.ndarray],
    structural: np.ndarray,
    col_j: int,
) -> np.ndarray:
    n = L.shape[0]
    out = np.ones(n, dtype=float)
    any_factor = np.zeros(n, dtype=bool)
    for k, w in enumerate(weights):
        if abs(w) <= _EPS:
            continue
        src = inverted_cols.get(k, L[:, k])
        for i in range(n):
            # Structural zero: no connection from k into row i.
            # Judged 0 (connected) is kept so the product becomes 0.
            if abs(float(structural[i, k])) <= _EPS:
                continue
            any_factor[i] = True
            base = float(src[i])
            if abs(base) <= _EPS:
                out[i] = 0.0
                continue
            if out[i] == 0.0:
                continue
            out[i] *= (abs(base) + _EPS) ** float(w)
    out[~any_factor] = 0.0
    return out


def _combine_custom(
    L: np.ndarray,
    weights: np.ndarray,
    inverted_cols: dict[int, np.ndarray],
    specs: list[NodeSpec],
    spec: NodeSpec,
    ctx: dict[str, Any],
) -> np.ndarray:
    if spec._combine_fn is None:
        raise StructureError(f"custom combiner on {spec.name!r} has no code")
    fn = spec._combine_fn
    n = L.shape[0]
    out = np.zeros(n, dtype=float)
    for i in range(n):
        inputs: dict[str, float] = {}
        raw: dict[str, float] = {}
        wmap: dict[str, float] = {}
        idents: dict[str, float] = {}
        for k, w in enumerate(weights):
            if abs(w) <= _EPS:
                continue
            name = specs[k].name
            raw_val = float(L[i, k])
            src = inverted_cols.get(k)
            score = float(src[i]) if src is not None else raw_val
            bound = bind_host_value(
                score if src is None else raw_val,
                float(w),
                spec.formula_binding,
                inverted=src is not None,
                invert_mode=spec.formula_invert_mode,
            )
            # When already inverted via inverted_cols, bind without re-inverting.
            if src is not None:
                bound = bind_host_value(
                    float(src[i]),
                    float(w),
                    spec.formula_binding,
                    inverted=False,
                    invert_mode=spec.formula_invert_mode,
                )
            inputs[name] = float(bound)
            raw[name] = raw_val
            wmap[name] = float(w)
            idents[to_identifier(name)] = float(bound)
        local_ctx = dict(ctx)
        local_ctx.update(idents)
        try:
            out[i] = float(
                fn(inputs, raw, wmap, _ctx=local_ctx, inputs=inputs, raw=raw, weights=wmap)
            )
        except StructureError:
            raise
        except Exception as exc:  # noqa: BLE001
            raise StructureError(
                f"combiner on {spec.name!r} failed at row {i}: {exc}"
            ) from exc
    return out


def step(
    M: np.ndarray,
    L: np.ndarray,
    specs: list[NodeSpec],
    *,
    unscaled: np.ndarray,
    structural: np.ndarray,
    v2_mode: bool,
    ctx: dict[str, Any],
) -> np.ndarray:
    """One feed-forward step: invert → combine → normalize → interpret → normalize."""
    n = M.shape[0]
    next_L = np.zeros((n, n), dtype=float)
    # Precompute inverted input columns when v2 inversion is active.
    inverted_cols: dict[int, np.ndarray] = {}
    if v2_mode:
        for k, spec in enumerate(specs):
            if not spec.inverted:
                continue
            inverted_cols[k] = _invert_column(
                L[:, k],
                binding=spec.formula_binding,
                invert_mode=spec.formula_invert_mode,
            )

    for j, spec in enumerate(specs):
        weights = M[:, j]
        # Sink column: treat as identity so priority does not drain.
        if float(np.sum(np.abs(weights))) <= _EPS:
            next_L[:, j] = 0.0
            next_L[j, j] = 1.0
            continue

        # Support: rows with any nonzero contribution from connected inputs.
        support = np.zeros(n, dtype=bool)
        for k, w in enumerate(weights):
            if abs(w) <= _EPS:
                continue
            support |= np.abs(L[:, k]) > _EPS

        if spec.combiner == COMBINER_MULTIPLICATIVE:
            col = _combine_multiplicative(L, weights, inverted_cols, structural, j)
        elif spec.combiner == COMBINER_CUSTOM:
            col = _combine_custom(L, weights, inverted_cols, specs, spec, ctx)
        else:
            col = _combine_trivial(L, weights, inverted_cols)

        # Capture pre-invert nonzero support for shift-normalize.
        if inverted_cols:
            pre_support = support
        else:
            pre_support = np.abs(col) > _EPS

        col = _normalize_support(col, pre_support) if inverted_cols else _normalize_column(col)

        step_ctx = dict(ctx)
        step_ctx["limit_matrix"] = L
        step_ctx["L"] = L
        col = _apply_node_interpreter(col, spec, step_ctx)
        if float(np.sum(np.abs(col))) <= _EPS:
            next_L[:, j] = 0.0
        else:
            next_L[:, j] = _normalize_column(col)
    return next_L


def _matrix_close(a: np.ndarray, b: np.ndarray, tol: float) -> bool:
    return bool(np.max(np.abs(a - b)) <= tol)


def stepwise_limit(
    M: np.ndarray,
    specs: list[NodeSpec],
    *,
    unscaled: np.ndarray | None = None,
    structural: np.ndarray | None = None,
    v2_mode: bool = False,
    names: list[str] | None = None,
    alt_indices: list[int] | None = None,
    helper_code: str = "",
    network_interpreter: str = "",
    tol: float = 1e-9,
    max_steps: int = 10_000,
    history: int = 64,
) -> tuple[np.ndarray, list[str]]:
    """
    Iterate the stepwise operator until convergence or Cesàro average over a cycle.

    Returns ``(limit_matrix, warnings)``.
    """
    warnings: list[str] = []
    n = M.shape[0]
    if n == 0:
        return np.zeros((0, 0), dtype=float), warnings
    U = unscaled if unscaled is not None else M
    S = structural if structural is not None else (np.abs(U) > _EPS).astype(float)
    labels = names or [f"n{i}" for i in range(n)]
    alts = alt_indices or []
    for spec in specs:
        spec.ensure_compiled(helper_code)

    ctx: dict[str, Any] = {
        "unscaled_supermatrix": np.asarray(U, dtype=float),
        "scaled_supermatrix": np.asarray(M, dtype=float),
        "names": list(labels),
        "idx": {name: i for i, name in enumerate(labels)},
        "alts": list(alts),
        "math": math,
        "np": np,
    }

    L = np.asarray(M, dtype=float).copy()
    # Make sink columns identity in the starting matrix too.
    for j in range(n):
        if float(np.sum(np.abs(L[:, j]))) <= _EPS:
            L[:, j] = 0.0
            L[j, j] = 1.0

    recent: list[np.ndarray] = [L.copy()]
    for _ in range(max_steps):
        ctx["limit_matrix"] = L
        nxt = step(
            M, L, specs, unscaled=U, structural=S, v2_mode=v2_mode, ctx=ctx
        )
        if _matrix_close(nxt, L, tol):
            return nxt, warnings
        # Detect cycle against recent iterates.
        period = None
        for p, old in enumerate(reversed(recent), start=1):
            if _matrix_close(nxt, old, tol):
                period = p
                break
        if period is not None and period > 1:
            cycle = recent[-period:] + [nxt]
            avg = np.mean(np.stack(cycle, axis=0), axis=0)
            warnings.append(
                f"Stepwise limit cycling with period {period}; using Cesàro average."
            )
            return avg, warnings
        recent.append(nxt.copy())
        if len(recent) > history:
            recent.pop(0)
        L = nxt

    warnings.append(
        f"Stepwise limit did not converge in {max_steps} steps; returning last iterate."
    )
    return L, warnings


def apply_network_interpreter(
    global_priority: np.ndarray,
    src: str,
    *,
    unscaled: np.ndarray,
    scaled: np.ndarray,
    limit: np.ndarray,
    names: list[str],
    alt_indices: list[int],
    helper_code: str = "",
) -> np.ndarray:
    """Apply a network-level interpreter to the whole global priority vector."""
    text = (src or "").strip()
    if not text:
        return global_priority
    fn = compile_interpreter(text, helper_code=helper_code)
    ctx = {
        "unscaled_supermatrix": np.asarray(unscaled, dtype=float),
        "scaled_supermatrix": np.asarray(scaled, dtype=float),
        "limit_matrix": np.asarray(limit, dtype=float),
        "names": list(names),
        "idx": {name: i for i, name in enumerate(names)},
        "alts": list(alt_indices),
        "math": math,
        "np": np,
    }
    try:
        result = fn(global_priority, _ctx=ctx, x=global_priority)
    except Exception as exc:  # noqa: BLE001
        raise StructureError(f"network interpreter failed: {exc}") from exc
    out = np.asarray(result, dtype=float).reshape(-1)
    if out.shape != global_priority.shape:
        raise StructureError(
            "network interpreter must return a vector matching the global priority"
        )
    total = float(np.sum(out))
    if abs(total) <= _EPS:
        return np.zeros_like(out)
    if float(np.min(out)) < 0:
        out = out - float(np.min(out))
        total = float(np.sum(out))
        if total <= _EPS:
            return np.zeros_like(out)
    return out / total


def build_node_specs(
    ordered_nodes: list[Any],
    *,
    default_binding: str = BINDING_MULTIPLY,
    default_invert_mode: str = INVERT_NORMAL,
    use_structures: bool = True,
) -> list[NodeSpec]:
    """Build NodeSpec list from model nodes (objects with the Node fields)."""
    specs: list[NodeSpec] = []
    for node in ordered_nodes:
        if use_structures:
            specs.append(
                NodeSpec(
                    name=node.name,
                    inverted=bool(getattr(node, "is_inverted", False)),
                    interpreter=str(getattr(node, "interpreter", "") or ""),
                    combiner=str(getattr(node, "combiner", COMBINER_TRIVIAL) or COMBINER_TRIVIAL),
                    combiner_expr=str(getattr(node, "combiner_expr", "") or ""),
                    formula_binding=str(
                        getattr(node, "formula_binding", None) or default_binding
                    ),
                    formula_invert_mode=str(
                        getattr(node, "formula_invert_mode", None) or default_invert_mode
                    ),
                )
            )
        else:
            specs.append(
                NodeSpec(
                    name=node.name,
                    inverted=bool(getattr(node, "is_inverted", False)),
                    formula_binding=default_binding,
                    formula_invert_mode=default_invert_mode,
                )
            )
    return specs
