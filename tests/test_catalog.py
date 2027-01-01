"""Decision-bound resolution, without importing packages from a model."""

from dataclasses import replace

import pytest

from smanp.resources.examples.inverse_cost.src.inverse_cost.analysis import Shortlist
from smanp.resources.examples.inverse_cost.src.inverse_cost.method import InverseCost
from smanp.catalog import Catalog, Release
from smanp.cli.main import main
from smanp.library import DecisionAPI
from smanp.plugin import Incomplete, inputs
from smanp.survey import build_survey, import_response
from smanp.survey.responses import ResponseError

OLD = Release("example.awesome", "1.4", "sha256:" + "1" * 64)
NEW = Release("example.awesome", "2.0", "sha256:" + "2" * 64)
OTHER = Release("example.other", "1.0", "sha256:" + "3" * 64)
METHOD = "example.awesome:cost"
ANALYSIS = "example.awesome:shortlist"
PRIORITIZERS = (
    "pairwise",
    "simplified",
    "direct",
    "ratings",
    "ranking",
    "ranking-ties",
)
ANALYSES = (
    "node_sensitivity",
    "influence",
    "rank_stability_alt",
    "monte_carlo",
    "structure_summary",
    "cohort_perspectives",
)


class Higher(InverseCost):
    def prioritize(self, payload, ctx):
        return dict(payload)


class PartialNumbers(inputs.Numbers):
    def parse(self, value, option_ids):
        if not isinstance(value, dict) or set(value) != set(option_ids):
            raise Incomplete("Enter a cost for every option")
        return super().parse(value, option_ids)


class Partial(InverseCost):
    payload = PartialNumbers(above=0)


def model(release, cls):
    api = DecisionAPI()
    api.catalog.bind(
        release, prioritizers={"cost": cls}, analyses={"shortlist": Shortlist}
    )
    goal = api.add_node(api.add_cluster("Goal").id, "Goal")
    a, b = [api.add_alternative(label) for label in ("A", "B")]
    for node in (a, b):
        api.connect(goal.id, node.id)
    net = api.decision.root
    key = net.comparison_key_node_cluster(goal.id, net.alternatives_cluster().id)
    vp = api.decision.view_points[0].id
    api.set_comparison_method(key, METHOD)
    api.set_judgment(key, vp, {a.id: 2, b.id: 4})
    analysis = api.add_analysis(
        ANALYSIS, options={"target": {"key": key, "view_point_id": vp}}
    )
    return api, key, vp, analysis.id, a.id, b.id


def test_simultaneous_answers_and_analysis():
    old = model(OLD, InverseCost)
    new = model(NEW, Higher)
    for record, expected in [(old, 2 / 3), (new, 1 / 3), (old, 2 / 3)]:
        api, key, vp, analysis, a, b = record
        assert api.local_priority(key, vp)[a] == pytest.approx(expected)
        assert api.run_analysis(analysis)["selected"] == [a if expected > 0.5 else b]
        assert any(item["key"] == key for item in api.build_survey()["items"])
    old[0].new()
    with pytest.raises(KeyError):
        old[0].catalog.method(METHOD)


def test_pins_conflicts_and_missing():
    catalog = Catalog()
    catalog.pin(OLD)
    for release in (NEW, replace(OLD, digest=NEW.digest)):
        with pytest.raises(ValueError, match="Conflicting"):
            catalog.bind(release, prioritizers={"cost": Higher})
    with pytest.raises(KeyError):
        catalog.method(METHOD)
    catalog.bind(OLD, prioritizers={"cost": InverseCost})
    with pytest.raises(ValueError, match="Duplicate"):
        catalog.bind(OLD, prioritizers={"cost": Higher})
    with pytest.raises(KeyError):
        catalog.analysis(ANALYSIS)
    assert catalog.release(OLD.package) == OLD


def test_collision_does_not_replace_a_bound_capability():
    catalog = Catalog()
    catalog.bind(OLD, prioritizers={"cost": InverseCost})
    catalog._methods[f"{OTHER.package}:cost"] = catalog.method(METHOD)
    with pytest.raises(ValueError, match="Collision"):
        catalog.bind(OTHER, prioritizers={"cost": Higher})
    assert catalog.method(METHOD).plugin.__class__ is InverseCost
    with pytest.raises(KeyError):
        catalog.release(OTHER.package)


@pytest.mark.parametrize("identity", ["direct", "smanp", "smanp.core", "bad:id"])
def test_reserved(identity):
    with pytest.raises(ValueError):
        replace(OLD, package=identity)


def test_aliases_independent_instances_and_cli(tmp_path, capsys):
    first, second = DecisionAPI(), DecisionAPI()
    assert set(PRIORITIZERS) <= {method.id for method in first.catalog.methods()}
    assert set(ANALYSES) <= {analysis.id for analysis in first.catalog.analyses()}
    for method_id in PRIORITIZERS:
        assert first.catalog.method(method_id) is not second.catalog.method(method_id)
        assert first.catalog.method(method_id).id == method_id
    for analysis_id in ANALYSES:
        assert first.catalog.analysis(analysis_id) is not second.catalog.analysis(
            analysis_id
        )
        assert first.catalog.analysis(analysis_id).id == analysis_id
    path = first.save(tmp_path / "simple")
    for command in ("methods", "list-analysis-types"):
        assert main([command]) == 0
        expected = capsys.readouterr().out
        assert main([command, str(path)]) == 0
        assert capsys.readouterr().out == expected


def test_plugin_survey_import_and_incomplete_answers():
    api, key, _vp, _analysis, a, b = model(OLD, InverseCost)
    spec = build_survey(api)
    (item,) = spec["items"]
    assert (item["method"], item["input"]["type"]) == (METHOD, "numbers")
    response = {
        "format": "smanp-response",
        "version": 1,
        "model": spec["model"],
        "participant": {"name": "Ada", "viewpoint": "Analyst"},
        "answers": {key: {a: 2, b: 4}},
    }
    import_response(api, response, source="ada.json")
    vp = api.decision.view_point_by_name("Analyst")
    assert vp is not None
    assert api.local_priority(key, vp.id)[a] == pytest.approx(2 / 3)

    api.catalog.bind(
        OTHER, prioritizers={"partial": Partial}, analyses={"shortlist": Shortlist}
    )
    api.set_comparison_method(key, "example.other:partial")
    spec = build_survey(api)
    incomplete = dict(response, model=spec["model"], answers={key: {a: 2}})
    with pytest.raises(ResponseError, match="incomplete"):
        import_response(api, incomplete, on_conflict="replace")
    invalid = dict(response, model=spec["model"], answers={key: {a: 0, b: 4}})
    with pytest.raises(ResponseError):
        import_response(api, invalid, on_conflict="replace")
    assert api.decision.root.judgments[key][vp.id] == {a: 2, b: 4}


def test_unavailable_plugin_method_does_not_use_an_alias():
    api = DecisionAPI()
    api.catalog.pin(OLD)
    goal = api.add_node(api.add_cluster("Goal").id, "Goal")
    a, b = [api.add_alternative(label) for label in ("A", "B")]
    for node in (a, b):
        api.connect(goal.id, node.id)
    net = api.decision.root
    key = net.comparison_key_node_cluster(goal.id, net.alternatives_cluster().id)
    net.comparison_methods[key] = METHOD
    vp = api.decision.view_points[0].id
    with pytest.raises(KeyError, match=METHOD):
        api.local_priority(key, vp)
    with pytest.raises(KeyError, match=METHOD):
        api.set_judgment(key, vp, {a.id: 2, b.id: 4})
    assert "direct" in {method.id for method in api.catalog.methods()}


def test_operations_use_declared_handlers_and_detached_inputs():
    from smanp.plugin import operation
    from smanp.plugins.operations import discover, invoke

    class EditableCost(InverseCost):
        @operation("read-costs", readonly=True)
        def read(self, ctx):
            return ctx.payload

        @operation("replace-costs")
        def write(self, ctx, costs):
            return costs

    api, key, vp, _, a, b = model(OLD, EditableCost)
    methods = discover(api, OLD.package)["methods"]
    assert [op["name"] for op in methods[0]["operations"]] == [
        "read-costs", "replace-costs"
    ]
    with pytest.raises(ValueError, match="Unknown operation"):
        invoke(api, METHOD, "prioritize", key, vp)
    snapshot = invoke(api, METHOD, "read-costs", key, vp)
    snapshot["result"][a] = 8
    assert api.local_priority(key, vp)[a] == pytest.approx(2 / 3)
    params = dict(data={a: 8, b: 4}, expected=snapshot["revision"])
    invoke(api, METHOD, "replace-costs", key, vp, **params)
    assert api.local_priority(key, vp)[a] == pytest.approx(1 / 3)
    with pytest.raises(ValueError, match="stale"):
        invoke(api, METHOD, "replace-costs", key, vp, **params)
