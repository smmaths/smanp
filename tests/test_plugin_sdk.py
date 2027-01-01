"""C1: the public API and examples are usable without the registries or desktop."""

import subprocess
import sys
from dataclasses import FrozenInstanceError
from pathlib import Path

import pytest

from smanp.resources.examples.inverse_cost.src.inverse_cost.analysis import Shortlist
from smanp.resources.examples.inverse_cost.src.inverse_cost.method import InverseCost
from smanp.plugin import (
    AnalysisContext,
    CalculationError,
    Comparison,
    Diagnostic,
    Incomplete,
    Invalid,
    Option,
    PriorityContext,
    PriorityResult,
    calculate,
    run_analysis,
)
from smanp.plugin.testing import assert_priorities, comparison


COSTS = {"b": 4, "a": 2}
PAIR = comparison({"a": "Same name", "b": "Same name"})


def test_worked_example():
    result = calculate(InverseCost(), COSTS, PAIR)
    assert tuple(result.priorities) == ("a", "b")
    assert_priorities(result, {"a": 2 / 3, "b": 1 / 3})
    ctx = AnalysisContext(PAIR, result)
    assert run_analysis(Shortlist(), ctx) == {"minimum": 0.5, "selected": ["a"]}
    assert run_analysis(Shortlist(), ctx, {"minimum": 1 / 3})["selected"] == ["a", "b"]
    squared = calculate(InverseCost(), COSTS, PAIR, settings={"exponent": 2})
    assert_priorities(squared, {"a": 0.8, "b": 0.2})
    tied = calculate(InverseCost(), {"a": 2, "b": 2}, PAIR)
    assert tied.diagnostics == (Diagnostic("Equal costs receive equal weights."),)
    assert run_analysis(Shortlist(), AnalysisContext(PAIR, tied))["selected"] == [
        "a",
        "b",
    ]


def test_headless_imports_in_clean_process():
    code = """
import sys
def guard(event, args):
    if event=="import" and args[0].startswith(("PySide","PyQt","matplotlib","smanp.library")):
        raise AssertionError(args[0])
sys.addaudithook(guard)
from smanp.resources.examples.inverse_cost.src.inverse_cost.analysis import Shortlist
from smanp.resources.examples.inverse_cost.src.inverse_cost.method import InverseCost
from smanp.plugin import AnalysisContext, calculate, run_analysis
from smanp.plugin.testing import comparison, assert_priorities
pair=comparison({"a":"A","b":"B"})
result=calculate(InverseCost(), {"a":2,"b":4}, pair)
assert_priorities(result, {"a":2/3,"b":1/3})
assert run_analysis(Shortlist(), AnalysisContext(pair,result))["selected"]==["a"]
assert "smanp.plugin.ui" not in sys.modules
"""
    subprocess.run(
        [sys.executable, "-S", "-c", code],
        cwd=Path(__file__).resolve().parents[1],
        check=True,
        timeout=20,
    )


def test_lazy_public_import_still_works():
    from smanp import DecisionAPI
    from smanp.library import DecisionAPI as Original

    assert DecisionAPI is Original


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"a": 1},
        {"a": 1, "x": 1},
        {"a": 1, "b": 2, "extra": 1},
        {"a": 1, "b": False},
        {"a": 1, "b": "2"},
        {"a": 0, "b": 1},
        {"a": -1, "b": 2},
        {"a": float("inf"), "b": 1},
        {"a": float("nan"), "b": 2},
    ],
)
def test_invalid_input_never_defaults(payload):
    with pytest.raises(Invalid, match="network/comparison/view"):
        calculate(InverseCost(), payload, PAIR)


@pytest.mark.parametrize(
    "raw",
    [
        None,
        [],
        {"a": 1},
        {"a": 1, "b": 1, "extra": 1},
        {"a": 1, "c": 1},
        {"a": 1, "b": -1},
        {"a": 0, "b": 0},
        {"a": True, "b": 1},
        {"a": 1, "b": "2"},
        {"a": float("nan"), "b": 1},
        {"a": float("inf"), "b": 1},
        {"a": 1e308, "b": 1e308},
    ],
)
def test_invalid_output_is_calculation_failure(raw):
    class Bad(InverseCost):
        def prioritize(self, payload, ctx):
            return raw

    with pytest.raises(
        CalculationError, match="example.cost:cost.*network/comparison/view"
    ):
        calculate(Bad(), COSTS, PAIR, capability_id="example.cost:cost")


def test_progress_and_failure_are_distinct():
    class Waiting(InverseCost):
        def validate(self, payload, ctx):
            raise Incomplete("Waiting for confirmation")

        def prioritize(self, payload, ctx):
            pytest.fail("Should not run")

    for status, payload in [("unanswered", None), ("incomplete", COSTS)]:
        result = calculate(Waiting(), payload, PAIR)
        assert_priorities(result, {"a": 0.5, "b": 0.5}, status=status)
        with pytest.raises(Invalid, match="complete judgment"):
            run_analysis(Shortlist(), AnalysisContext(PAIR, result))
    assert_priorities(calculate(Waiting(), None, comparison({"x": "Only"})), {"x": 1})

    class Failed(InverseCost):
        def prioritize(self, payload, ctx):
            raise Incomplete("Too late")

    with pytest.raises(CalculationError, match="Too late"):
        calculate(Failed(), COSTS, PAIR)

    class Infeasible(InverseCost):
        def diagnose(self, payload, ctx):
            return [Diagnostic("No solution", "error")]

    with pytest.raises(CalculationError, match="No solution"):
        calculate(Infeasible(), COSTS, PAIR)


def test_detached_read_only_context():
    scale = {"high": 3}
    pair = Comparison("n", "cmp", "vp", PAIR.options, rating_scales=scale)
    scale["high"] = 4

    class Inspect(InverseCost):
        def prioritize(self, payload, ctx):
            assert ctx.rating_scales["high"] == 3
            with pytest.raises(TypeError):
                payload["a"] = 0
            with pytest.raises(TypeError):
                ctx.rating_scales["high"] = 2
            with pytest.raises(FrozenInstanceError):
                ctx.options[0].name = "other"
            with pytest.raises(FrozenInstanceError):
                ctx.settings.exponent = 2
            return super().prioritize(payload, ctx)

    result = calculate(Inspect(), COSTS, pair)
    with pytest.raises(TypeError):
        result.priorities["a"] = 0
    with pytest.raises(Invalid):
        Comparison("n", "cmp", "vp", (Option("a", "A"), Option("a", "B")))
    with pytest.raises(Invalid):
        AnalysisContext(pair, PriorityResult({"z": 1}, "ready"))


@pytest.mark.parametrize(
    "settings", [{"exponent": True}, {"exponent": 3}, {"extra": 2}]
)
def test_settings(settings):
    with pytest.raises(Invalid):
        calculate(InverseCost(), COSTS, PAIR, settings=settings)


@pytest.mark.parametrize(
    "options",
    [{"minimum": True}, {"minimum": float("nan")}, {"minimum": 2}, {"other": 1}],
)
def test_analysis_options(options):
    with pytest.raises(Invalid):
        run_analysis(
            Shortlist(),
            AnalysisContext(PAIR, calculate(InverseCost(), COSTS, PAIR)),
            options,
        )


@pytest.mark.parametrize(
    "bad", [float("nan"), float("-inf"), object(), {1: "bad key"}, (1, 2)]
)
def test_nested_analysis_result_must_be_finite_json(bad):
    class Bad(Shortlist):
        def run(self, ctx, options):
            return {"rows": [{"value": bad}]}

    with pytest.raises(CalculationError, match="Priority shortlist"):
        run_analysis(
            Bad(), AnalysisContext(PAIR, calculate(InverseCost(), COSTS, PAIR))
        )


def test_editor_load_has_no_side_effects(qtbot):
    from smanp.resources.examples.inverse_cost.src.inverse_cost.ui import CostEditor
    from smanp.plugin.ui import EditorActions

    writes = []

    def write(value=None):
        writes.append(value)
        return True

    actions = EditorActions(
        write,
        write,
        lambda payload: calculate(InverseCost(), payload, PAIR),
        write,
        write,
    )

    class Noisy(CostEditor):
        def load(self, payload):
            super().load(payload)
            self.commit(payload)
            self.commit_settings({})
            self.clear()
            self.set_draft(payload)

    editor = Noisy(PriorityContext(**vars(PAIR), settings=None), actions)
    qtbot.addWidget(editor)
    editor.display(COSTS)
    assert_priorities(editor.preview(COSTS), {"a": 2 / 3, "b": 1 / 3})
    assert writes == []
    editor.save_costs()
    assert writes == [COSTS]


def test_unavailable_capabilities_cannot_default_or_run():
    with pytest.raises(CalculationError, match="missing:method"):
        calculate(None, None, PAIR, capability_id="missing:method")
    ctx = AnalysisContext(PAIR, calculate(InverseCost(), COSTS, PAIR))
    with pytest.raises(CalculationError, match="missing:analysis"):
        run_analysis(None, ctx, capability_id="missing:analysis")

    class NeedsSynthesis(Shortlist):
        requires_synthesizer = True

        def run(self, ctx, options):
            pytest.fail("Requires a synthesizer")

    with pytest.raises(Invalid, match="synthesis"):
        run_analysis(NeedsSynthesis(), ctx)
