"""Acceptance tests for examples/advanced-synthesis packages."""

from __future__ import annotations

import importlib.util
import math
import sys
import tempfile
from pathlib import Path

import pytest

from smanp.library import DecisionAPI
from smanp.model.decision import COMBINE_LIMIT_THEN_AVERAGE
from smanp.model.network import COMBINER_TRIVIAL

ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = ROOT / "examples" / "advanced-synthesis"
RECIPES_PATH = EXAMPLES / "recipes.py"


def _load_recipes():
    spec = importlib.util.spec_from_file_location("adv_recipes", RECIPES_PATH)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules["adv_recipes"] = mod
    spec.loader.exec_module(mod)
    return mod


recipes = _load_recipes()


def _require(slug: str) -> Path:
    path = EXAMPLES / f"{slug}.smanp"
    assert path.exists(), f"Missing {path}; run examples/advanced-synthesis/build_examples.py"
    return path


def _open(slug: str) -> DecisionAPI:
    api = DecisionAPI()
    api.open(_require(slug))
    return api


def _node(api: DecisionAPI, name: str, network_id: str | None = None):
    return recipes._node_by_name(api, name, network_id=network_id)


def _col(net: dict, col_name: str, row_name: str) -> float:
    labels = net["labels"]
    return float(net["limit"][labels.index(row_name)][labels.index(col_name)])


def _unscaled(net: dict, col_name: str, row_name: str) -> float:
    labels = net["labels"]
    return float(net["unscaled"][labels.index(row_name)][labels.index(col_name)])


def _syn(api: DecisionAPI, name: str):
    syn = api.decision.synthesizer_by_name(name)
    assert syn is not None, f"Missing synthesizer {name}"
    return syn


def _clone(api: DecisionAPI) -> DecisionAPI:
    with tempfile.TemporaryDirectory() as td:
        path = Path(td) / "clone.smanp"
        api.save(path)
        out = DecisionAPI()
        out.open(path)
        return out


def _finite_normalized(scores: dict[str, float]) -> None:
    assert scores
    assert all(math.isfinite(v) for v in scores.values())
    assert all(v >= -1e-12 for v in scores.values())
    assert abs(sum(scores.values()) - 1.0) < 1e-8


def _semantic_match(slug: str) -> None:
    """Checked-in package matches a fresh recipe build (scores + key features)."""
    packaged = _open(slug)
    fresh = recipes.recipe_by_slug(slug).build()
    with tempfile.TemporaryDirectory() as td:
        path = Path(td) / f"{slug}.smanp"
        fresh.save(path)
        reopened = DecisionAPI()
        reopened.open(path)

    p_scores = packaged.synthesize()["scores"]
    f_scores = reopened.synthesize()["scores"]
    assert set(p_scores) == set(f_scores)
    for name in p_scores:
        assert abs(p_scores[name] - f_scores[name]) < 1e-9

    # Feature persistence (interpreters / inversions / mode).
    assert packaged.decision.subnetwork_mode == reopened.decision.subnetwork_mode
    assert packaged.get_context_markdown().strip()
    assert packaged.decision.helper_code == reopened.decision.helper_code
    assert packaged.decision.root.interpreter == reopened.decision.root.interpreter

    def _feature_map(api: DecisionAPI) -> dict[str, tuple]:
        out = {}
        for cluster in api.decision.root.clusters:
            for node in cluster.nodes:
                out[node.name] = (
                    bool(node.is_inverted),
                    (node.interpreter or "").strip(),
                    node.combiner,
                    (node.combiner_expr or "").strip(),
                )
        return out

    assert _feature_map(packaged) == _feature_map(reopened)


@pytest.mark.parametrize("recipe", recipes.RECIPES, ids=lambda r: r.slug)
def test_package_exists_and_round_trips(recipe) -> None:
    api = _open(recipe.slug)
    result = api.synthesize()
    _finite_normalized(result["scores"])
    assert result["ranks"]
    assert api.get_context_markdown().strip()
    # Save / reopen / synthesize again.
    with tempfile.TemporaryDirectory() as td:
        path = Path(td) / f"{recipe.slug}.smanp"
        api.save(path)
        again = DecisionAPI()
        again.open(path)
        again_scores = again.synthesize()["scores"]
        for name, score in result["scores"].items():
            assert abs(again_scores[name] - score) < 1e-9


@pytest.mark.parametrize("recipe", recipes.RECIPES, ids=lambda r: r.slug)
def test_checked_in_matches_recipe(recipe) -> None:
    _semantic_match(recipe.slug)


# ---------------------------------------------------------------------------
# 01–05
# ---------------------------------------------------------------------------


def test_01_community_cafe_access_cutoff_not_veto() -> None:
    api = _open("01-community-cafe")
    result = api.synthesize()
    net = result["networks"][0]
    assert abs(_col(net, "Access", "Atrium")) < 1e-12
    assert result["scores"]["Atrium"] > 0
    assert _node(api, "Access").interpreter.strip()


def test_02_library_room_network_veto() -> None:
    packaged = _open("02-library-room")
    result = packaged.synthesize()
    assert abs(result["scores"]["Loft"]) < 1e-12
    assert (_node(packaged, "Capacity").interpreter or "").strip() == "x"
    # Same-path stepwise control: clear network veto, keep Capacity no-op.
    ctrl = recipes.recipe_by_slug("02-library-room").build()
    ctrl.set_network_interpreter("")
    baseline = ctrl.synthesize()
    assert baseline["ranks"][0]["name"] == "Loft"
    # Commons/Study keep order and relative ratio after veto.
    assert result["scores"]["Commons"] > result["scores"]["Study"]
    assert baseline["scores"]["Commons"] > baseline["scores"]["Study"]
    base_ratio = baseline["scores"]["Commons"] / baseline["scores"]["Study"]
    res_ratio = result["scores"]["Commons"] / result["scores"]["Study"]
    assert abs(base_ratio - res_ratio) < 1e-9


def test_03_cold_chain_multiplicative_and_structural_skip() -> None:
    api = _open("03-cold-chain-carrier")
    result = api.synthesize()
    assert abs(result["scores"]["Swift"]) < 1e-12
    assert result["scores"]["Local"] > 0
    # Adding Scan→Local with judged zero vetoes Local.
    mutated = recipes.build_cold_chain_carrier()
    scan = _node(mutated, "Scan")
    local = _node(mutated, "Local")
    swift = _node(mutated, "Swift")
    steady = _node(mutated, "Steady")
    mutated.connect(scan.id, local.id)
    recipes.set_direct(
        mutated,
        scan.id,
        recipes._alts_id(mutated),
        {swift.id: 9.0, steady.id: 6.0, local.id: 0.0},
    )
    zeroed = mutated.synthesize()
    assert abs(zeroed["scores"]["Local"]) < 1e-12


def test_04_mobile_library_soft_gate() -> None:
    api = _open("04-mobile-library-route")
    result = api.synthesize()
    assert result["scores"]["Express"] > 0
    assert result["ranks"][0]["name"] != "Express"
    assert "sigmoid" in api.decision.helper_code
    ctrl = recipes.recipe_by_slug("04-mobile-library-route").build()
    ctrl.set_node_combiner(_node(ctrl, "Goal").id, COMBINER_TRIVIAL)
    ctrl.set_node_interpreter(_node(ctrl, "Reach").id, "x")
    additive = ctrl.synthesize()
    assert additive["ranks"][0]["name"] == "Express"
    # Helper / Reliability column sanity: Reliability raw share for Express is low.
    net = result["networks"][0]
    assert _col(net, "Reliability", "Express") < _col(net, "Reliability", "Loop")


def test_05_makerspace_outcomes_activation() -> None:
    api = _open("05-makerspace-training")
    result = api.synthesize()
    net = result["networks"][0]
    sq_ratio = _col(net, "Outcomes", "Mentored") / _col(net, "Outcomes", "SelfPaced")
    ctrl = recipes.recipe_by_slug("05-makerspace-training").build()
    ctrl.set_node_interpreter(_node(ctrl, "Outcomes").id, "x")
    identity = ctrl.synthesize()
    inet = identity["networks"][0]
    id_ratio = _col(inet, "Outcomes", "Mentored") / _col(inet, "Outcomes", "SelfPaced")
    assert sq_ratio > id_ratio


# ---------------------------------------------------------------------------
# 06–10
# ---------------------------------------------------------------------------


def test_06_community_van_signed_inversion() -> None:
    api = _open("06-community-van")
    result = api.synthesize()
    assert _node(api, "MaintenanceBurden").is_inverted
    assert all(v >= -1e-12 for v in result["scores"].values())
    ctrl = recipes.recipe_by_slug("06-community-van").build()
    ctrl.set_node_inverted(_node(ctrl, "MaintenanceBurden").id, False)
    ctrl.set_node_interpreter(_node(ctrl, "Utility").id, "x")
    cleared = ctrl.synthesize()
    assert result["scores"]["Electric"] > cleared["scores"]["Electric"]
    assert result["scores"]["Compact"] < cleared["scores"]["Compact"]


def test_07_school_backup_probabilistic_inversion() -> None:
    api = _open("07-school-backup-power")
    prob = api.synthesize(_syn(api, "Probabilistic").id)
    signed = api.synthesize(_syn(api, "Signed").id)
    assert abs(sum(prob["scores"].values()) - 1.0) < 1e-8
    assert abs(sum(signed["scores"].values()) - 1.0) < 1e-8
    # Signed and probabilistic Goal-path scores differ (not just ranks).
    assert max(abs(prob["scores"][k] - signed["scores"][k]) for k in prob["scores"]) > 1e-6
    ctrl = recipes.recipe_by_slug("07-school-backup-power").build()
    ctrl.set_node_inverted(_node(ctrl, "NoiseBurden").id, False)
    ctrl.set_node_interpreter(_node(ctrl, "Readiness").id, "x")
    cleared = ctrl.synthesize(_syn(ctrl, "Probabilistic").id)
    assert prob["scores"]["Generator"] < cleared["scores"]["Generator"]


def test_08_municipal_service_desk_v1_bocr() -> None:
    api = _open("08-municipal-service-desk")
    assert api.decision.subnetwork_mode == "v1"
    assert _node(api, "Costs").is_inverted
    assert _node(api, "Risks").is_inverted
    result = api.synthesize(_syn(api, "AdditiveBOCR").id)
    _finite_normalized(result["scores"])
    ctrl = recipes.recipe_by_slug("08-municipal-service-desk").build()
    ctrl.set_node_inverted(_node(ctrl, "Costs").id, False)
    ctrl.set_node_inverted(_node(ctrl, "Risks").id, False)
    cleared = ctrl.synthesize(_syn(ctrl, "AdditiveBOCR").id)
    assert result["scores"] != cleared["scores"]
    # Four host leaves attached.
    assert len(api.decision.v1_subnetworks) == 4


def test_09_regional_organics_v2_child_feed() -> None:
    api = _open("09-regional-organics")
    result = api.synthesize()
    net = result["networks"][0]
    # Child (2,9,5) → square → renormalize.
    expected = [4 / 110, 81 / 110, 25 / 110]
    got = [_unscaled(net, "Diversion", a) for a in ("Hub", "District", "Contract")]
    assert all(abs(a - b) < 1e-9 for a, b in zip(got, expected, strict=True))
    assert result["ranks"][0]["name"] == "District"
    # Detach feed → parent judgment (9,5,2) restores Hub lead.
    ctrl = recipes.recipe_by_slug("09-regional-organics").build()
    diversion = _node(ctrl, "Diversion")
    conn = next(
        c
        for c in ctrl.decision.root.connections
        if c.source_node_id == diversion.id and c.dest_cluster_id == recipes._alts_id(ctrl)
    )
    ctrl.delete_subnetwork(connection_id=conn.id)
    detached = ctrl.synthesize()
    assert detached["ranks"][0]["name"] == "Hub"
    # Child interpreter off.
    ctrl2 = recipes.recipe_by_slug("09-regional-organics").build()
    child_id = next(iter(ctrl2.decision.v2_subnetworks.values()))
    ctrl2.set_network_interpreter("", network_id=child_id)
    goal = next(
        n
        for c in ctrl2.decision.network(child_id).clusters
        for n in c.nodes
        if n.name == "Goal"
    )
    ctrl2.set_node_interpreter(goal.id, "x", network_id=child_id)
    plain = ctrl2.synthesize()
    pnet = plain["networks"][0]
    plain_got = [_unscaled(pnet, "Diversion", a) for a in ("Hub", "District", "Contract")]
    assert all(abs(a - b) < 1e-9 for a, b in zip(plain_got, [2 / 16, 9 / 16, 5 / 16], strict=True))


def test_10_neighborhood_grocery_feedback() -> None:
    api = _open("10-neighborhood-grocery")
    result = api.synthesize()
    _finite_normalized(result["scores"])
    # Declared feedback edges: each alternative → Service and Demand.
    root = api.decision.root
    service = _node(api, "Service")
    demand = _node(api, "Demand")
    for alt_name in ("Market", "Cooperative", "Mobile"):
        alt = _node(api, alt_name)
        dests = set()
        for conn in root.connections:
            if conn.source_node_id != alt.id:
                continue
            dests.update(conn.dest_node_ids)
        assert service.id in dests and demand.id in dests
    # Removing Demand activation changes scores.
    ctrl = recipes.recipe_by_slug("10-neighborhood-grocery").build()
    ctrl.set_node_interpreter(_node(ctrl, "Demand").id, "x")
    identity = ctrl.synthesize()
    assert max(abs(result["scores"][k] - identity["scores"][k]) for k in result["scores"]) > 1e-6


# ---------------------------------------------------------------------------
# 11–15
# ---------------------------------------------------------------------------


def test_11_stormwater_veto_and_signed_burden() -> None:
    api = _open("11-stormwater-retrofit")
    result = api.synthesize()
    assert abs(result["scores"]["Basin"]) < 1e-12
    ctrl = recipes.recipe_by_slug("11-stormwater-retrofit").build()
    ctrl.set_network_interpreter("")
    ctrl.set_node_interpreter(_node(ctrl, "Retention").id, "x")
    no_veto = ctrl.synthesize()
    assert no_veto["scores"]["Basin"] > 0
    ctrl2 = recipes.recipe_by_slug("11-stormwater-retrofit").build()
    ctrl2.set_node_inverted(_node(ctrl2, "MaintenanceBurden").id, False)
    cleared = ctrl2.synthesize()
    assert cleared["scores"] != result["scores"]


def test_12_district_pump_diagnostics_gate() -> None:
    api = _open("12-district-pump-maintenance")
    result = api.synthesize(_syn(api, "Probabilistic").id)
    net = result["networks"][0]
    assert abs(_col(net, "Diagnostics", "Reactive")) < 1e-12
    assert abs(result["scores"]["Reactive"]) < 1e-12
    ctrl = recipes.recipe_by_slug("12-district-pump-maintenance").build()
    ctrl.set_node_inverted(_node(ctrl, "StaffBurden").id, False)
    cleared = ctrl.synthesize(_syn(ctrl, "Probabilistic").id)
    # Staff inversion still independent of Diagnostics veto.
    assert abs(cleared["scores"]["Reactive"]) < 1e-12
    assert cleared["scores"]["Scheduled"] != result["scores"]["Scheduled"]


def test_13_community_capital_v1_nonlinear_leaf() -> None:
    api = _open("13-community-capital-projects")
    assert api.decision.subnetwork_mode == "v1"
    assert _node(api, "Costs").is_inverted and _node(api, "Risks").is_inverted
    benefits = _node(api, "Benefits")
    leaf_id = api.decision.v1_subnetworks[benefits.id]
    leaf = api.decision.network(leaf_id)
    assert leaf.interpreter.strip() == "x ** 1.5"
    goal = next(n for c in leaf.clusters for n in c.nodes if n.name == "Goal")
    assert goal.combiner == "multiplicative"
    result = api.synthesize(_syn(api, "AdditiveBOCR").id)
    _finite_normalized(result["scores"])
    # Host-clear control changes AdditiveBOCR outcome.
    ctrl = recipes.recipe_by_slug("13-community-capital-projects").build()
    ctrl.set_node_inverted(_node(ctrl, "Costs").id, False)
    ctrl.set_node_inverted(_node(ctrl, "Risks").id, False)
    cleared = ctrl.synthesize(_syn(ctrl, "AdditiveBOCR").id)
    assert result["scores"] != cleared["scores"]


def test_14_bike_share_nested_v2_feeds() -> None:
    api = _open("14-bike-share-docks")
    result = api.synthesize()
    net = result["networks"][0]
    expected = [9 / 19, 4 / 19, 6 / 19]
    got = [_unscaled(net, "Access", a) for a in ("Station", "Market", "Campus")]
    assert all(abs(a - b) < 1e-9 for a, b in zip(got, expected, strict=True))
    assert abs(result["scores"]["Station"]) < 1e-12
    # Detach nested Reach→Alternatives child → fallback (4,5,9).
    ctrl = recipes.recipe_by_slug("14-bike-share-docks").build()
    access = _node(ctrl, "Access")
    conn = next(
        c
        for c in ctrl.decision.root.connections
        if c.source_node_id == access.id and c.dest_cluster_id == recipes._alts_id(ctrl)
    )
    child_id = ctrl.decision.v2_subnetworks[conn.id]
    child = ctrl.decision.network(child_id)
    reach = next(n for c in child.clusters for n in c.nodes if n.name == "Reach")
    nconn = next(
        c
        for c in child.connections
        if c.source_node_id == reach.id and c.dest_cluster_id == child.alternatives_cluster().id
    )
    ctrl.delete_subnetwork(connection_id=nconn.id)
    detached = ctrl.synthesize()
    dnet = detached["networks"][0]
    fallback = [_unscaled(dnet, "Access", a) for a in ("Station", "Market", "Campus")]
    assert all(abs(a - b) < 1e-9 for a, b in zip(fallback, [4 / 18, 5 / 18, 9 / 18], strict=True))


def test_15_district_reuse_hub_viewpoints() -> None:
    api = _open("15-district-reuse-hub")
    ops = api.synthesize(_syn(api, "OperationsOnly").id)
    com = api.synthesize(_syn(api, "CommunityOnly").id)
    assert ops["ranks"][0]["name"] != com["ranks"][0]["name"]
    # Both mixing orders run without unexpected warnings.
    atl = api.synthesize(_syn(api, "Standard").id)
    lta_syn = api.add_synthesizer(
        "LimitThenAvg",
        combine=COMBINE_LIMIT_THEN_AVERAGE,
        use_structures=True,
        view_point_ids=[vp.id for vp in api.decision.view_points],
    )
    lta = api.synthesize(lta_syn.id)
    assert not (atl.get("warnings") or [])
    assert not (lta.get("warnings") or [])
    _finite_normalized(atl["scores"])
    _finite_normalized(lta["scores"])

    def lead_ratio(scores: dict[str, float]) -> float:
        ranked = sorted(scores.values(), reverse=True)
        return ranked[0] / ranked[1]

    with_interp = recipes.recipe_by_slug("15-district-reuse-hub").build()
    with_scores = with_interp.synthesize(_syn(with_interp, "OperationsOnly").id)["scores"]
    without = recipes.recipe_by_slug("15-district-reuse-hub").build()
    without.set_network_interpreter("")
    without.set_node_interpreter(_node(without, "Recovery").id, "x")
    without_scores = without.synthesize(_syn(without, "OperationsOnly").id)["scores"]
    assert lead_ratio(with_scores) > lead_ratio(without_scores)


pytestmark = pytest.mark.usefixtures("review_example_code")
