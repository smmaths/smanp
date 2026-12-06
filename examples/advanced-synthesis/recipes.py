"""Version-controlled recipes for advanced-synthesis example models.

Each recipe builds a fully judged DecisionAPI model. Scores are synthetic;
archetypes/papers are cited only as inspiration (not replications).
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from smanp.library import DecisionAPI
from smanp.model.decision import (
    BINDING_MULTIPLY,
    FORMULA_ADDITIVE,
    INVERT_NORMAL,
    INVERT_PROBABILISTIC,
)
from smanp.model.network import COMBINER_CUSTOM, COMBINER_MULTIPLICATIVE, Node


@dataclass(frozen=True)
class Recipe:
    slug: str
    title: str
    archetype: str
    features: str
    source: str
    build: Callable[[], DecisionAPI]


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _vp(api: DecisionAPI) -> str:
    return api.decision.view_points[0].id


def _net(api: DecisionAPI, network_id: str | None = None):
    return api.decision.network(network_id)


def _alts_id(api: DecisionAPI, network_id: str | None = None) -> str:
    return _net(api, network_id).alternatives_cluster().id


def _node_by_name(api: DecisionAPI, name: str, network_id: str | None = None) -> Node:
    for cluster in _net(api, network_id).clusters:
        for node in cluster.nodes:
            if node.name == name:
                return node
    raise KeyError(name)


def new_model(name: str, *, mode: str = "v2") -> DecisionAPI:
    api = DecisionAPI()
    api.new(name)
    api.set_subnetwork_mode(mode)
    return api


def add_baseline(api: DecisionAPI) -> None:
    if api.decision.synthesizer_by_name("Baseline") is None:
        api.add_synthesizer("Baseline", use_structures=False)


def set_context(api: DecisionAPI, body: str) -> None:
    api.set_context_markdown(body.strip() + "\n")


def connect_all(
    api: DecisionAPI,
    source_id: str,
    dest_nodes: list[Node],
    *,
    network_id: str | None = None,
) -> None:
    for dest in dest_nodes:
        api.connect(source_id, dest.id, network_id=network_id)


def set_direct(
    api: DecisionAPI,
    source_id: str,
    dest_cluster_id: str,
    scores: dict[str, float],
    *,
    network_id: str | None = None,
    view_point_id: str | None = None,
) -> None:
    net = _net(api, network_id)
    key = net.comparison_key_node_cluster(source_id, dest_cluster_id)
    api.set_comparison_method(key, "direct", network_id=network_id)
    api.set_judgment(key, view_point_id or _vp(api), scores, network_id=network_id)


def set_cluster_weights(
    api: DecisionAPI,
    source_cluster_id: str,
    weights: dict[str, float],
    *,
    network_id: str | None = None,
    view_point_id: str | None = None,
) -> None:
    net = _net(api, network_id)
    key = net.comparison_key_clusters(source_cluster_id)
    api.set_comparison_method(key, "direct", network_id=network_id)
    api.set_judgment(key, view_point_id or _vp(api), weights, network_id=network_id)


def add_alts(api: DecisionAPI, names: list[str], *, network_id: str | None = None) -> list[Node]:
    return [api.add_alternative(n, network_id=network_id) for n in names]


def flat_hierarchy(
    api: DecisionAPI,
    *,
    criteria: list[str],
    alternatives: list[str],
    criterion_weights: list[float],
    alt_scores: dict[str, list[float] | None],
    goal_name: str = "Goal",
) -> tuple[Node, dict[str, Node], list[Node]]:
    """Goal → criteria → alternatives with direct judgments.

    ``alt_scores[c]`` is a list aligned with ``alternatives``, or ``None`` to
    skip that criterion→alternative edge entirely for that alternative index
    (pass a list with ``None`` entries for missing edges).
    """
    gcl = api.add_cluster("GoalCluster", x=40, y=40)
    goal = api.add_node(gcl.id, goal_name)
    ccl = api.add_cluster("Criteria", x=280, y=40)
    crit = {name: api.add_node(ccl.id, name) for name in criteria}
    alts = add_alts(api, alternatives)
    connect_all(api, goal.id, list(crit.values()))
    for cname, scores in alt_scores.items():
        cnode = crit[cname]
        for i, aname in enumerate(alternatives):
            if scores is None:
                continue
            if scores[i] is None:
                continue
            api.connect(cnode.id, alts[i].id)
    set_direct(
        api,
        goal.id,
        ccl.id,
        {crit[n].id: float(w) for n, w in zip(criteria, criterion_weights, strict=True)},
    )
    alts_cid = _alts_id(api)
    for cname, scores in alt_scores.items():
        if scores is None:
            continue
        payload = {
            alts[i].id: float(scores[i])
            for i, _ in enumerate(alternatives)
            if scores[i] is not None
        }
        if not payload:
            continue
        set_direct(api, crit[cname].id, alts_cid, payload)
    return goal, crit, alts


def normalize_triplet(values: list[float]) -> list[float]:
    total = sum(max(0.0, float(v)) for v in values)
    if total <= 0:
        n = len(values)
        return [1.0 / n] * n if n else []
    return [max(0.0, float(v)) / total for v in values]


# ---------------------------------------------------------------------------
# 01–05 focused
# ---------------------------------------------------------------------------


def build_community_cafe() -> DecisionAPI:
    api = new_model("Community Cafe — Access Cutoff")
    api.add_rating_scale(
        "CafeIntensity",
        {"poor": 0.1, "fair": 0.4, "strong": 0.8, "excellent": 1.0},
    )
    alts = ["Atrium", "Courtyard", "Annex"]
    gcl = api.add_cluster("GoalCluster")
    goal = api.add_node(gcl.id, "Goal")
    ccl = api.add_cluster("Criteria")
    taste = api.add_node(ccl.id, "Taste")
    access = api.add_node(ccl.id, "Access")
    nodes = add_alts(api, alts)
    connect_all(api, goal.id, [taste, access])
    connect_all(api, taste.id, nodes)
    connect_all(api, access.id, nodes)
    set_direct(api, goal.id, ccl.id, {taste.id: 0.6, access.id: 0.4})
    alts_cid = _alts_id(api)
    for src, words in (
        (taste, ["excellent", "strong", "fair"]),
        (access, ["poor", "excellent", "strong"]),
    ):
        key = api.decision.root.comparison_key_node_cluster(src.id, alts_cid)
        api.set_comparison_method(key, "ratings")
        api.set_judgment(key, _vp(api), {nodes[i].id: words[i] for i in range(3)})
    api.set_node_interpreter(access.id, "np.where(x >= 0.12, x, 0)")
    add_baseline(api)
    set_context(
        api,
        """# Community Cafe

Synthetic ratings hierarchy inspired by the *Ratings Lunch* SuperDecisions
fixture (structure only: ratings intensities, not copied judgments).

**Feature:** node interpreter cutoff on Access.

**Inspect:** Access limit column zeros Atrium (poor → normalized share < 0.12)
while global alternative priority for Atrium stays positive — a criterion
cutoff is not a veto.
""",
    )
    return api


def build_library_room() -> DecisionAPI:
    api = new_model("Library Room — Network Veto")
    goal, crit, alts = flat_hierarchy(
        api,
        criteria=["Capacity", "Quiet", "StepFree"],
        alternatives=["Loft", "Commons", "Study"],
        criterion_weights=[0.55, 0.40, 0.05],
        alt_scores={
            "Capacity": [9, 6, 3],
            "Quiet": [8, 6, 4],
            "StepFree": [0, 1, 1],
        },
    )
    api.set_network_interpreter(
        """
def interpret(x):
    s = idx["StepFree"]
    out = x.copy()
    for i in alts:
        if unscaled_supermatrix[i, s] == 0:
            out[i] = 0.0
    return out
""".strip()
    )
    # Keep the structures path on stepwise (network interpreters alone do not).
    api.set_node_interpreter(crit["Capacity"].id, "x")
    add_baseline(api)
    set_context(
        api,
        """# Library Room

Synthetic flat hierarchy inspired by *Car.sdmod* (goal→criteria→alts only).

**Feature:** network interpreter veto using `unscaled_supermatrix`.
Capacity carries a no-op `x` interpreter so Standard stays on the stepwise
path (a network interpreter alone would use pyanp globals).

**Inspect:** Stepwise no-veto control ranks Loft first; with the veto Loft is
exactly zero and Commons/Study keep their relative ratio. Baseline
(`use_structures=False`) is not the right “starts first” oracle here.
""",
    )
    return api


def build_cold_chain_carrier() -> DecisionAPI:
    api = new_model("Cold Chain Carrier — Multiplicative AND")
    alts = ["Swift", "Steady", "Local"]
    # Scan has no edge to Local (structural skip).
    scores = {
        "Coverage": [9.0, 7.0, 5.0],
        "Temperature": [0.0, 8.0, 7.0],
        "Scan": [9.0, 6.0, None],
    }
    goal, crit, nodes = flat_hierarchy(
        api,
        criteria=["Coverage", "Temperature", "Scan"],
        alternatives=alts,
        criterion_weights=[0.5, 0.2, 0.3],
        alt_scores=scores,
    )
    api.set_node_combiner(goal.id, COMBINER_MULTIPLICATIVE)
    add_baseline(api)
    set_context(
        api,
        """# Cold Chain Carrier

Domain inspired by Gencer & Gürpınar (2007) supplier-selection ANP
(https://doi.org/10.1016/j.apm.2006.10.002) — original criteria/alternatives
and synthetic scores; not a replication.

**Feature:** multiplicative Goal combiner; structural vs judged zeros.

**Inspect:** Swift (Temperature=0) gets zero Goal contribution; Local stays
positive because Scan→Local is missing (structural skip). Adding a Scan edge
with judged 0 would veto Local.
""",
    )
    return api


SIGMOID_HELPER = """
def sigmoid(value, center, width):
    import math
    return 1.0 / (1.0 + math.exp(-(float(value) - float(center)) / float(width)))
""".strip()


def build_mobile_library_route() -> DecisionAPI:
    api = new_model("Mobile Library Route — Soft Gate")
    goal, crit, alts = flat_hierarchy(
        api,
        criteria=["Reach", "Reliability", "Coverage"],
        alternatives=["Express", "Loop", "Branch"],
        criterion_weights=[0.45, 0.15, 0.40],
        alt_scores={
            "Reach": [9, 7, 5],
            "Reliability": [1, 8, 6],
            "Coverage": [9, 7, 5],
        },
    )
    api.set_helper_code(SIGMOID_HELPER)
    api.set_node_combiner(
        goal.id,
        COMBINER_CUSTOM,
        expr="sum(inputs.values()) * sigmoid(raw['Reliability'], 0.25, 0.04)",
        binding=BINDING_MULTIPLY,
    )
    add_baseline(api)
    set_context(
        api,
        """# Mobile Library Route

Compact hierarchy inspired by *Lunch.sdmod* scale only.

**Feature:** custom Goal combiner with soft Reliability gate + helper_code.

**Inspect:** Express loses the lead vs Baseline but retains positive priority
(soft gate, not hard veto).
""",
    )
    return api


def build_makerspace_training() -> DecisionAPI:
    api = new_model("Makerspace Training — Multi-level Activation")
    alts_names = ["Bootcamp", "Mentored", "SelfPaced"]
    gcl = api.add_cluster("GoalCluster")
    goal = api.add_node(gcl.id, "Goal")
    mid = api.add_cluster("MidCriteria")
    delivery = api.add_node(mid.id, "Delivery")
    outcomes = api.add_node(mid.id, "Outcomes")
    leaf = api.add_cluster("LeafCriteria")
    schedule = api.add_node(leaf.id, "Schedule")
    costfit = api.add_node(leaf.id, "CostFit")
    retention = api.add_node(leaf.id, "Retention")
    independence = api.add_node(leaf.id, "Independence")
    alts = add_alts(api, alts_names)
    connect_all(api, goal.id, [delivery, outcomes])
    connect_all(api, delivery.id, [schedule, costfit])
    connect_all(api, outcomes.id, [retention, independence])
    for leaf_node in (schedule, costfit, retention, independence):
        connect_all(api, leaf_node.id, alts)
    set_direct(api, goal.id, mid.id, {delivery.id: 0.35, outcomes.id: 0.65})
    set_direct(api, delivery.id, leaf.id, {schedule.id: 0.6, costfit.id: 0.4})
    set_direct(api, outcomes.id, leaf.id, {retention.id: 0.6, independence.id: 0.4})
    alts_cid = _alts_id(api)
    for node, trip in (
        (schedule, [5, 7, 9]),
        (costfit, [4, 6, 9]),
        (retention, [4, 9, 6]),
        (independence, [8, 7, 5]),
    ):
        set_direct(api, node.id, alts_cid, {alts[i].id: float(trip[i]) for i in range(3)})
    api.set_node_interpreter(outcomes.id, "x ** 2")
    add_baseline(api)
    set_context(
        api,
        """# Makerspace Training

Multi-level hierarchy inspired by *Car_3Lvl.sdmod* (depth only).

**Feature:** node interpreter activation `x ** 2` on Outcomes.

**Inspect:** Outcomes column increases Mentored-to-SelfPaced ratio vs identity
control; final rank need not reverse.
""",
    )
    return api


# ---------------------------------------------------------------------------
# 06–10 inversion / subnets / feedback
# ---------------------------------------------------------------------------


def build_community_van() -> DecisionAPI:
    api = new_model("Community Van — Signed Inversion")
    goal, crit, alts = flat_hierarchy(
        api,
        criteria=["Utility", "MaintenanceBurden"],
        alternatives=["Compact", "Electric", "Refurbished"],
        criterion_weights=[0.4, 0.6],
        alt_scores={
            "Utility": [6, 9, 7],
            "MaintenanceBurden": [9, 2, 6],
        },
    )
    api.set_node_inverted(crit["MaintenanceBurden"].id, True)
    # Keep stepwise path comparable when toggling structures off vs on:
    # inversion alone in v2 triggers stepwise even without interpreters.
    add_baseline(api)
    set_context(
        api,
        """# Community Van

Inspired by *SuperDecisions_AHP_Car_selection.sdmod* as a compact car-like
hierarchy (not copied).

**Feature:** signed (`normal`) inversion on MaintenanceBurden (larger = worse).

**Inspect:** Electric rises relative to Compact vs Baseline; Structure shows
a subtle red outline on MaintenanceBurden (no subnet badge).
""",
    )
    return api


def build_school_backup_power() -> DecisionAPI:
    api = new_model("School Backup Power — Probabilistic Inversion")
    goal, crit, alts = flat_hierarchy(
        api,
        criteria=["Readiness", "NoiseBurden"],
        alternatives=["Battery", "Generator", "Hybrid"],
        criterion_weights=[0.35, 0.65],
        alt_scores={
            "Readiness": [6, 9, 8],
            "NoiseBurden": [1, 9, 4],
        },
    )
    api.set_node_inverted(crit["NoiseBurden"].id, True)
    api.add_synthesizer(
        "Probabilistic",
        formula_invert_mode=INVERT_PROBABILISTIC,
        use_structures=True,
    )
    api.add_synthesizer(
        "Signed",
        formula_invert_mode=INVERT_NORMAL,
        use_structures=True,
    )
    add_baseline(api)
    set_context(
        api,
        """# School Backup Power

BOCR polarity idea inspired by Wijnmalen (2007)
(https://doi.org/10.1016/j.mcm.2007.03.020) — synthetic hierarchy, not a BOCR
replication. NoiseBurden values are relative burden shares, not event probs.

**Feature:** probabilistic vs signed inversion on NoiseBurden.

**Inspect:** Compare Probabilistic vs Signed synthesizers and Baseline;
Generator's relative standing falls when inversion is on.
""",
    )
    return api


def build_municipal_service_desk() -> DecisionAPI:
    api = new_model("Municipal Service Desk — v1 BOCR", mode="v1")
    alts = ["Central", "Local", "Hybrid"]
    # Seed alternatives on the control root before creating host leaves.
    add_alts(api, alts)
    hosts_cl = api.add_cluster("Merits")
    hosts = {
        "Benefits": api.add_node(hosts_cl.id, "Benefits"),
        "Opportunities": api.add_node(hosts_cl.id, "Opportunities"),
        "Costs": api.add_node(hosts_cl.id, "Costs"),
        "Risks": api.add_node(hosts_cl.id, "Risks"),
    }
    # Control-style: merits get global weight from a Goal comparison into Merits.
    gcl = api.add_cluster("GoalCluster")
    goal = api.add_node(gcl.id, "Goal")
    connect_all(api, goal.id, list(hosts.values()))
    weights = {
        "Benefits": 0.35,
        "Opportunities": 0.15,
        "Costs": 0.30,
        "Risks": 0.20,
    }
    set_direct(
        api,
        goal.id,
        hosts_cl.id,
        {hosts[n].id: w for n, w in weights.items()},
    )
    leaf_scores = {
        "Benefits": [9, 5, 8],
        "Opportunities": [7, 5, 9],
        "Costs": [9, 4, 6],
        "Risks": [8, 4, 5],
    }
    for hname, trip in leaf_scores.items():
        child = api.create_subnetwork(parent_node_id=hosts[hname].id)
        # Leaf: Assessment → alternatives (seeded/synced from root)
        acl = api.add_cluster("Assessment", network_id=child.id)
        assess = api.add_node(acl.id, "Assessment", network_id=child.id)
        leaf_alts = _net(api, child.id).alternatives_cluster().nodes
        by_name = {n.name: n for n in leaf_alts}
        ordered = [by_name[n] for n in alts]
        connect_all(api, assess.id, ordered, network_id=child.id)
        set_direct(
            api,
            assess.id,
            _alts_id(api, child.id),
            {ordered[i].id: float(trip[i]) for i in range(3)},
            network_id=child.id,
        )
    api.set_node_inverted(hosts["Costs"].id, True)
    api.set_node_inverted(hosts["Risks"].id, True)
    api.add_synthesizer(
        "AdditiveBOCR",
        formula_kind=FORMULA_ADDITIVE,
        formula_binding=BINDING_MULTIPLY,
        formula_invert_mode=INVERT_NORMAL,
    )
    add_baseline(api)
    set_context(
        api,
        """# Municipal Service Desk

Inspired by *Best_web_browser_StrategicRatings.sdmod* v1 merit hosts and
Wijnmalen (2007) BOCR polarity discussion — original hosts/scores.

**Feature:** v1 BOCR with Costs/Risks inverted; additive synthesizer.

**Inspect:** Red dots on Costs/Risks hosts; AdditiveBOCR subtracts inverted
hosts once. Compare with hosts unmarked inverted.
""",
    )
    return api


def build_regional_organics() -> DecisionAPI:
    api = new_model("Regional Organics — v2 Child Feed")
    alts = ["Hub", "District", "Contract"]
    goal, crit, nodes = flat_hierarchy(
        api,
        criteria=["Diversion", "HaulBurden"],
        alternatives=alts,
        criterion_weights=[0.6, 0.4],
        alt_scores={
            "Diversion": [9, 5, 2],
            "HaulBurden": [8, 3, 5],
        },
    )
    # Attach v2 child on Diversion → Alternatives
    conn = None
    for c in api.decision.root.connections:
        if c.source_node_id == crit["Diversion"].id and c.dest_cluster_id == _alts_id(api):
            conn = c
            break
    assert conn is not None
    child = api.create_subnetwork(connection_id=conn.id)
    gcl = api.add_cluster("GoalCluster", network_id=child.id)
    cgoal = api.add_node(gcl.id, "Goal", network_id=child.id)
    child_alts = add_alts(api, alts, network_id=child.id)
    connect_all(api, cgoal.id, child_alts, network_id=child.id)
    set_direct(
        api,
        cgoal.id,
        _alts_id(api, child.id),
        {child_alts[i].id: float(v) for i, v in enumerate([2, 9, 5])},
        network_id=child.id,
    )
    api.set_network_interpreter("x ** 2", network_id=child.id)
    add_baseline(api)
    set_context(
        api,
        """# Regional Organics

Domain inspired by Khan & Faisal (2008) municipal waste disposal ANP
(https://doi.org/10.1016/j.wasman.2007.06.015) — synthetic alternatives.

**Feature:** v2 child on Diversion→Alternatives replaces parent locals;
child network interpreter `x ** 2`.

**Inspect:** Parent unscaled Diversion column matches child globals (squared
then renormalized), not the parent judgment (9,5,2). District leads vs feed
detached.
""",
    )
    return api


def build_neighborhood_grocery() -> DecisionAPI:
    api = new_model("Neighborhood Grocery — Alt Feedback")
    alts_names = ["Market", "Cooperative", "Mobile"]
    gcl = api.add_cluster("GoalCluster")
    goal = api.add_node(gcl.id, "Goal")
    ccl = api.add_cluster("Criteria")
    service = api.add_node(ccl.id, "Service")
    demand = api.add_node(ccl.id, "Demand")
    alts = add_alts(api, alts_names)
    # Goal → criteria
    connect_all(api, goal.id, [service, demand])
    set_direct(api, goal.id, ccl.id, {service.id: 0.5, demand.id: 0.5})
    # Criteria → alternatives
    connect_all(api, service.id, alts)
    connect_all(api, demand.id, alts)
    alts_cid = _alts_id(api)
    set_direct(api, service.id, alts_cid, {alts[i].id: float(v) for i, v in enumerate([8, 7, 5])})
    set_direct(api, demand.id, alts_cid, {alts[i].id: float(v) for i, v in enumerate([6, 8, 5])})
    # Alternative feedback → Service/Demand
    feedback = [[0.8, 0.2], [0.25, 0.75], [0.5, 0.5]]
    for i, anode in enumerate(alts):
        api.connect(anode.id, service.id)
        api.connect(anode.id, demand.id)
        # Self-loop within Alternatives cluster
        api.connect(anode.id, anode.id)
        # Cluster weights: 20% self-loop Alternatives, 80% Criteria
        set_cluster_weights(
            api,
            alts_cid,
            {alts_cid: 0.2, ccl.id: 0.8},
        )
        set_direct(
            api,
            anode.id,
            ccl.id,
            {service.id: feedback[i][0], demand.id: feedback[i][1]},
        )
        # Self-loop within alts: equal among connected self only
        set_direct(api, anode.id, alts_cid, {anode.id: 1.0})
    # Criteria self-loops
    for cnode in (service, demand):
        api.connect(cnode.id, cnode.id)
        set_cluster_weights(api, ccl.id, {ccl.id: 0.2, alts_cid: 0.8})
        set_direct(api, cnode.id, ccl.id, {cnode.id: 1.0})
    api.set_node_interpreter(demand.id, "x ** 1.15")
    add_baseline(api)
    set_context(
        api,
        """# Neighborhood Grocery

Alternative-feedback theme inspired by *Hamburger.sdmod* (not a BigBurger
copy): alternatives influence Service/Demand.

**Feature:** within-network feedback + Demand interpreter `x ** 1.15`.

**Inspect:** Scores stay normalized; removing feedback edges changes results;
check Synthesis warnings if any cycle average appears.
""",
    )
    return api


# ---------------------------------------------------------------------------
# 11–15 integrated
# ---------------------------------------------------------------------------


def build_stormwater_retrofit() -> DecisionAPI:
    api = new_model("Stormwater Retrofit — Veto + Signed Burden")
    goal, crit, alts = flat_hierarchy(
        api,
        criteria=["Retention", "MaintenanceBurden", "Permit"],
        alternatives=["Basin", "Swale", "PocketWetland"],
        criterion_weights=[0.60, 0.30, 0.10],
        alt_scores={
            "Retention": [9, 6, 8],
            "MaintenanceBurden": [8, 3, 5],
            "Permit": [0, 1, 1],
        },
    )
    api.set_node_inverted(crit["MaintenanceBurden"].id, True)
    api.set_node_combiner(
        goal.id,
        COMBINER_CUSTOM,
        expr="sum(inputs.values())",
        binding=BINDING_MULTIPLY,
    )
    api.set_network_interpreter(
        """
def interpret(x):
    p = idx["Permit"]
    out = x.copy()
    for i in alts:
        if unscaled_supermatrix[i, p] == 0:
            out[i] = 0.0
    return out
""".strip()
    )
    add_baseline(api)
    set_context(
        api,
        """# Stormwater Retrofit

Inspired by *CompleteHierarchy_Dam.sdmod* depth theme and Keyvanfar et al.
(2021) retention-pond ANP (https://doi.org/10.1016/j.ecolind.2020.107317) —
synthetic options only.

**Features:** signed inversion + custom Goal sum + Permit network veto.

**Inspect:** Basin is zero only with the network veto; MaintenanceBurden
inversion affects Goal contributions vs clear-flag control.
""",
    )
    return api


def build_district_pump_maintenance() -> DecisionAPI:
    api = new_model("District Pump Maintenance — Soft Diagnostics Gate")
    goal, crit, alts = flat_hierarchy(
        api,
        criteria=["Uptime", "StaffBurden", "Diagnostics"],
        alternatives=["Reactive", "Scheduled", "ConditionBased"],
        criterion_weights=[0.50, 0.25, 0.25],
        alt_scores={
            "Uptime": [4, 7, 9],
            "StaffBurden": [3, 9, 5],
            "Diagnostics": [4, 6, 9],
        },
    )
    api.set_node_inverted(crit["StaffBurden"].id, True)
    api.add_synthesizer(
        "Probabilistic",
        formula_invert_mode=INVERT_PROBABILISTIC,
        use_structures=True,
    )
    # Diagnostics cutoff: normalized Diagnostic scores for Reactive are
    # 4/(4+6+9)=0.2105 < 0.23 → zeroed.
    api.set_node_interpreter(crit["Diagnostics"].id, "np.where(x >= 0.23, x, 0)")
    # Probabilistic invert mode on the Goal combiner (structures path).
    api.set_node_combiner(
        goal.id,
        COMBINER_MULTIPLICATIVE,
        invert_mode=INVERT_PROBABILISTIC,
    )
    add_baseline(api)
    set_context(
        api,
        """# District Pump Maintenance

Inspired by maintenance-strategy ANP case studies
(https://doi.org/10.1108/13552511211226166) — fictional plant options.

**Features:** probabilistic StaffBurden inversion + multiplicative Goal +
Diagnostics node cutoff (< 0.23).

**Inspect:** Reactive Diagnostics column entry zeros; Goal product then
vetoes Reactive. Clear StaffBurden inversion as a separate control.
""",
    )
    return api


def _leaf_alts_ordered(api: DecisionAPI, names: list[str], network_id: str) -> list[Node]:
    by_name = {n.name: n for n in _net(api, network_id).alternatives_cluster().nodes}
    return [by_name[n] for n in names]


def build_community_capital_projects() -> DecisionAPI:
    api = new_model("Community Capital Projects — v1 Nonlinear Leaf", mode="v1")
    alts = ["Trail", "Hall", "Market"]
    add_alts(api, alts)
    hosts_cl = api.add_cluster("Merits")
    hosts = {
        "Benefits": api.add_node(hosts_cl.id, "Benefits"),
        "Opportunities": api.add_node(hosts_cl.id, "Opportunities"),
        "Costs": api.add_node(hosts_cl.id, "Costs"),
        "Risks": api.add_node(hosts_cl.id, "Risks"),
    }
    gcl = api.add_cluster("GoalCluster")
    goal = api.add_node(gcl.id, "Goal")
    connect_all(api, goal.id, list(hosts.values()))
    set_direct(
        api,
        goal.id,
        hosts_cl.id,
        {
            hosts["Benefits"].id: 0.40,
            hosts["Opportunities"].id: 0.15,
            hosts["Costs"].id: 0.30,
            hosts["Risks"].id: 0.15,
        },
    )
    leaf_flat = {
        "Opportunities": [6, 5, 9],
        "Costs": [3, 9, 6],
        "Risks": [4, 8, 5],
    }
    # Flat host leaves first so Benefits can reuse synced alternatives.
    for hname, trip in leaf_flat.items():
        child = api.create_subnetwork(parent_node_id=hosts[hname].id)
        acl = api.add_cluster("Assessment", network_id=child.id)
        assess = api.add_node(acl.id, "Assessment", network_id=child.id)
        ordered = _leaf_alts_ordered(api, alts, child.id)
        connect_all(api, assess.id, ordered, network_id=child.id)
        set_direct(
            api,
            assess.id,
            _alts_id(api, child.id),
            {ordered[i].id: float(trip[i]) for i in range(3)},
            network_id=child.id,
        )
    # Benefits leaf is richer: Goal → Reach/Durability → alts, multiplicative + interpreter
    bchild = api.create_subnetwork(parent_node_id=hosts["Benefits"].id)
    bg = api.add_cluster("GoalCluster", network_id=bchild.id)
    bgoal = api.add_node(bg.id, "Goal", network_id=bchild.id)
    bc = api.add_cluster("Criteria", network_id=bchild.id)
    reach = api.add_node(bc.id, "Reach", network_id=bchild.id)
    dur = api.add_node(bc.id, "Durability", network_id=bchild.id)
    balts = _leaf_alts_ordered(api, alts, bchild.id)
    connect_all(api, bgoal.id, [reach, dur], network_id=bchild.id)
    connect_all(api, reach.id, balts, network_id=bchild.id)
    connect_all(api, dur.id, balts, network_id=bchild.id)
    set_direct(
        api,
        bgoal.id,
        bc.id,
        {reach.id: 0.65, dur.id: 0.35},
        network_id=bchild.id,
    )
    set_direct(
        api,
        reach.id,
        _alts_id(api, bchild.id),
        {balts[i].id: float(v) for i, v in enumerate([8, 9, 6])},
        network_id=bchild.id,
    )
    set_direct(
        api,
        dur.id,
        _alts_id(api, bchild.id),
        {balts[i].id: float(v) for i, v in enumerate([7, 5, 9])},
        network_id=bchild.id,
    )
    api.set_node_combiner(bgoal.id, COMBINER_MULTIPLICATIVE, network_id=bchild.id)
    api.set_network_interpreter("x ** 1.5", network_id=bchild.id)
    api.set_node_inverted(hosts["Costs"].id, True)
    api.set_node_inverted(hosts["Risks"].id, True)
    api.add_synthesizer(
        "AdditiveBOCR",
        formula_kind=FORMULA_ADDITIVE,
        formula_binding=BINDING_MULTIPLY,
        formula_invert_mode=INVERT_NORMAL,
    )
    add_baseline(api)
    set_context(
        api,
        """# Community Capital Projects

Inspired by Dikmen et al. (2007) project appraisal ANP
(https://doi.org/10.1139/l07-006) and WebBrowser v1 hosts — synthetic.

**Features:** v1 BOCR + Benefits leaf multiplicative combiner + leaf network
interpreter `x ** 1.5`.

**Inspect:** Benefits leaf reshapes host scores; Costs/Risks invert once in
parent AdditiveBOCR.
""",
    )
    return api


def build_bike_share_docks() -> DecisionAPI:
    api = new_model("Bike Share Docks — Nested v2 Feeds")
    alts = ["Station", "Market", "Campus"]
    goal, crit, nodes = flat_hierarchy(
        api,
        criteria=["Access", "RebalanceBurden", "Crossing"],
        alternatives=alts,
        criterion_weights=[0.50, 0.35, 0.15],
        alt_scores={
            "Access": [4, 9, 5],  # overridden by child feed
            "RebalanceBurden": [8, 6, 3],
            "Crossing": [0, 1, 1],
        },
    )
    api.set_node_inverted(crit["RebalanceBurden"].id, True)
    api.set_node_combiner(
        goal.id,
        COMBINER_CUSTOM,
        expr="sum(inputs.values())",
        binding=BINDING_MULTIPLY,
    )
    api.set_network_interpreter(
        """
def interpret(x):
    c = idx["Crossing"]
    out = x.copy()
    for i in alts:
        if unscaled_supermatrix[i, c] == 0:
            out[i] = 0.0
    return out
""".strip()
    )
    # First child on Access→Alternatives
    conn = next(
        c
        for c in api.decision.root.connections
        if c.source_node_id == crit["Access"].id and c.dest_cluster_id == _alts_id(api)
    )
    child = api.create_subnetwork(connection_id=conn.id)
    cg = api.add_cluster("GoalCluster", network_id=child.id)
    cgoal = api.add_node(cg.id, "Goal", network_id=child.id)
    cc = api.add_cluster("Criteria", network_id=child.id)
    reach = api.add_node(cc.id, "Reach", network_id=child.id)
    # Fallback alts on first child if nested detached — still connect Reach→alts
    calts = add_alts(api, alts, network_id=child.id)
    connect_all(api, cgoal.id, [reach], network_id=child.id)
    connect_all(api, reach.id, calts, network_id=child.id)
    set_direct(api, cgoal.id, cc.id, {reach.id: 1.0}, network_id=child.id)
    # Fallback direct on Reach (overridden by nested child when present)
    set_direct(
        api,
        reach.id,
        _alts_id(api, child.id),
        {calts[i].id: float(v) for i, v in enumerate([4, 5, 9])},
        network_id=child.id,
    )
    # Nested child on Reach→Alternatives
    nconn = next(
        c
        for c in api.decision.network(child.id).connections
        if c.source_node_id == reach.id
        and c.dest_cluster_id == _alts_id(api, child.id)
    )
    nested = api.create_subnetwork(connection_id=nconn.id, network_id=child.id)
    ng = api.add_cluster("GoalCluster", network_id=nested.id)
    ngoal = api.add_node(ng.id, "Goal", network_id=nested.id)
    nalts = add_alts(api, alts, network_id=nested.id)
    connect_all(api, ngoal.id, nalts, network_id=nested.id)
    set_direct(
        api,
        ngoal.id,
        _alts_id(api, nested.id),
        {nalts[i].id: float(v) for i, v in enumerate([9, 4, 6])},
        network_id=nested.id,
    )
    add_baseline(api)
    set_context(
        api,
        """# Bike Share Docks

Domain inspired by GIS-MCDM bike-sharing station ranking
(https://doi.org/10.3390/axioms11060263) which used AHP/TOPSIS — this is an
original ANP/v2 demonstration, not that method.

**Features:** nested v2 feeds + RebalanceBurden inversion + Crossing veto +
custom Goal sum.

**Inspect:** Nested (9,4,6) reaches root Access unscaled column; Station zeros
after Crossing gate; detach nested child to see fallback (4,5,9).
""",
    )
    return api


def build_district_reuse_hub() -> DecisionAPI:
    api = new_model("District Reuse Hub — Feedback + Viewpoints")
    alts_names = ["Depot", "Library", "PopUp"]
    # Two viewpoints
    ops = api.decision.view_points[0]
    api.decision.view_points[0].name = "Operations"
    community = api.add_view_point("Community")
    gcl = api.add_cluster("GoalCluster")
    goal = api.add_node(gcl.id, "Goal")
    ccl = api.add_cluster("Criteria")
    recovery = api.add_node(ccl.id, "Recovery")
    burden = api.add_node(ccl.id, "OperatingBurden")
    participation = api.add_node(ccl.id, "Participation")
    alts = add_alts(api, alts_names)
    connect_all(api, goal.id, [recovery, burden, participation])
    for cnode in (recovery, burden, participation):
        connect_all(api, cnode.id, alts)
        api.connect(cnode.id, cnode.id)
    alts_cid = _alts_id(api)
    ops_w = {recovery.id: 0.45, burden.id: 0.40, participation.id: 0.15}
    com_w = {recovery.id: 0.25, burden.id: 0.20, participation.id: 0.55}
    crit_nodes = [recovery, burden, participation]
    ops_scores = {
        "Recovery": [9, 5, 6],
        "OperatingBurden": [3, 9, 6],
        "Participation": [5, 7, 9],
    }
    com_scores = {
        "Recovery": [7, 6, 8],
        "OperatingBurden": [5, 8, 4],
        "Participation": [4, 9, 8],
    }
    by_crit = {n.name: n for n in crit_nodes}
    for vp_id, weights, scores in (
        (ops.id, ops_w, ops_scores),
        (community.id, com_w, com_scores),
    ):
        set_direct(api, goal.id, ccl.id, weights, view_point_id=vp_id)
        for cname, trip in scores.items():
            cnode = by_crit[cname]
            set_direct(
                api,
                cnode.id,
                alts_cid,
                {alts[i].id: float(trip[i]) for i in range(3)},
                view_point_id=vp_id,
            )
            set_cluster_weights(
                api,
                ccl.id,
                {ccl.id: 0.2, alts_cid: 0.8},
                view_point_id=vp_id,
            )
            set_direct(api, cnode.id, ccl.id, {cnode.id: 1.0}, view_point_id=vp_id)
    feedback = [
        [0.55, 0.30, 0.15],
        [0.20, 0.35, 0.45],
        [0.20, 0.20, 0.60],
    ]
    for i, anode in enumerate(alts):
        api.connect(anode.id, recovery.id)
        api.connect(anode.id, burden.id)
        api.connect(anode.id, participation.id)
        api.connect(anode.id, anode.id)
        for vp_id in (ops.id, community.id):
            set_cluster_weights(
                api,
                alts_cid,
                {alts_cid: 0.2, ccl.id: 0.8},
                view_point_id=vp_id,
            )
            set_direct(
                api,
                anode.id,
                ccl.id,
                {
                    recovery.id: feedback[i][0],
                    burden.id: feedback[i][1],
                    participation.id: feedback[i][2],
                },
                view_point_id=vp_id,
            )
            set_direct(api, anode.id, alts_cid, {anode.id: 1.0}, view_point_id=vp_id)
    api.set_node_inverted(burden.id, True)
    api.set_node_combiner(
        goal.id,
        COMBINER_CUSTOM,
        expr="sum(inputs.values())",
        binding=BINDING_MULTIPLY,
        invert_mode=INVERT_PROBABILISTIC,
    )
    api.set_network_interpreter(
        """
def interpret(x):
    out = x.copy()
    for i in alts:
        out[i] = float(out[i]) ** 2
    return out
""".strip()
    )
    api.add_synthesizer(
        "OperationsOnly",
        view_point_ids=[ops.id],
        use_structures=True,
    )
    api.add_synthesizer(
        "CommunityOnly",
        view_point_ids=[community.id],
        use_structures=True,
    )
    add_baseline(api)
    set_context(
        api,
        """# District Reuse Hub

Themes from Khan & Faisal (2008) waste-disposal ANP and alternative feedback
from *AthleticShoes.sdmod* — original network and judgments.

**Features:** alt feedback + probabilistic OperatingBurden inversion + custom
Goal sum + network interpreter squaring alternative components; two viewpoints.

**Inspect:** OperationsOnly vs CommunityOnly differ; mixed Standard averages
them; no unexpected convergence warnings.
""",
    )
    return api


# ---------------------------------------------------------------------------
# Catalog
# ---------------------------------------------------------------------------

RECIPES: list[Recipe] = [
    Recipe(
        "01-community-cafe",
        "Community Cafe",
        "ratings hierarchy",
        "node interpreter cutoff",
        "Ratings Lunch.sdmod (structure)",
        build_community_cafe,
    ),
    Recipe(
        "02-library-room",
        "Library Room",
        "flat hierarchy",
        "network veto interpreter",
        "Car.sdmod (structure)",
        build_library_room,
    ),
    Recipe(
        "03-cold-chain-carrier",
        "Cold Chain Carrier",
        "hierarchy",
        "multiplicative combiner",
        "Gencer & Gürpınar 2007 (domain)",
        build_cold_chain_carrier,
    ),
    Recipe(
        "04-mobile-library-route",
        "Mobile Library Route",
        "compact hierarchy",
        "custom gated combiner",
        "Lunch.sdmod (scale)",
        build_mobile_library_route,
    ),
    Recipe(
        "05-makerspace-training",
        "Makerspace Training",
        "multi-level hierarchy",
        "node activation interpreter",
        "Car_3Lvl.sdmod (depth)",
        build_makerspace_training,
    ),
    Recipe(
        "06-community-van",
        "Community Van",
        "hierarchy",
        "signed inversion",
        "SuperDecisions_AHP_Car_selection.sdmod",
        build_community_van,
    ),
    Recipe(
        "07-school-backup-power",
        "School Backup Power",
        "hierarchy",
        "probabilistic inversion",
        "Wijnmalen 2007 (polarity)",
        build_school_backup_power,
    ),
    Recipe(
        "08-municipal-service-desk",
        "Municipal Service Desk",
        "v1 BOCR",
        "host inversion + additive formula",
        "Best_web_browser_StrategicRatings.sdmod; Wijnmalen 2007",
        build_municipal_service_desk,
    ),
    Recipe(
        "09-regional-organics",
        "Regional Organics",
        "v2 child feed",
        "connection subnet + child interpreter",
        "Khan & Faisal 2008 (domain)",
        build_regional_organics,
    ),
    Recipe(
        "10-neighborhood-grocery",
        "Neighborhood Grocery",
        "alt feedback network",
        "feedback + node interpreter",
        "Hamburger.sdmod (theme)",
        build_neighborhood_grocery,
    ),
    Recipe(
        "11-stormwater-retrofit",
        "Stormwater Retrofit",
        "hierarchy",
        "inversion + combiner + veto",
        "CompleteHierarchy_Dam.sdmod; Keyvanfar et al. 2021",
        build_stormwater_retrofit,
    ),
    Recipe(
        "12-district-pump-maintenance",
        "District Pump Maintenance",
        "hierarchy",
        "probabilistic invert + multiplicative + cutoff",
        "maintenance strategy ANP case DOI 10.1108/13552511211226166",
        build_district_pump_maintenance,
    ),
    Recipe(
        "13-community-capital-projects",
        "Community Capital Projects",
        "v1 BOCR + leaf structures",
        "leaf combiner/interpreter + host invert",
        "Dikmen et al. 2007; WebBrowser v1 pattern",
        build_community_capital_projects,
    ),
    Recipe(
        "14-bike-share-docks",
        "Bike Share Docks",
        "nested v2 feeds",
        "nested feeds + invert + veto + combiner",
        "Axioms 2022 bike-sharing GIS-MCDM (domain only)",
        build_bike_share_docks,
    ),
    Recipe(
        "15-district-reuse-hub",
        "District Reuse Hub",
        "feedback + viewpoints",
        "all three + viewpoints",
        "Khan & Faisal 2008; AthleticShoes.sdmod feedback theme",
        build_district_reuse_hub,
    ),
]


def recipe_by_slug(slug: str) -> Recipe:
    for r in RECIPES:
        if r.slug == slug:
            return r
    raise KeyError(slug)
