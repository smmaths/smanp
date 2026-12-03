#!/usr/bin/env python3
"""Build HomePurchase murder-house example variants and a results CSV.

Produces one ``.smanp`` per solution under ``examples/murder-house/``, plus
``examples/murder-house/results.csv`` for the article.
"""

from __future__ import annotations

import csv
import shutil
from pathlib import Path

from smanp.library import DecisionAPI
from smanp.model.network import COMBINER_CUSTOM, COMBINER_MULTIPLICATIVE

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "murder-house"

CRITERIA = [
    "Safety",
    "Price",
    "Schools",
    "Commute",
    "Size",
    "Yard",
    "Kitchen",
    "Neighborhood",
    "Noise",
    "Light",
    "Parking",
    "Condition",
    "Age",
    "Taxes",
    "HOA",
    "Flood",
    "Transit",
    "Shops",
    "Parks",
    "Style",
]

HOUSES = [
    "MurderHouse",
    "HonestHouse",
    "BargainBungalow",
    "FamilyColonial",
    "FixerUpper",
    "CondoCentral",
    "SuburbanRanch",
    "CraftsmanCharm",
    "NewBuildNest",
    "QuietCottage",
]

# Per-house scores on non-Safety criteria (0..1). MurderHouse is ideal.
# HonestHouse is strong and balanced; others are mixed.
BASE_SCORES: dict[str, float] = {
    "MurderHouse": 1.0,
    "HonestHouse": 0.85,
    "BargainBungalow": 0.55,
    "FamilyColonial": 0.70,
    "FixerUpper": 0.40,
    "CondoCentral": 0.60,
    "SuburbanRanch": 0.65,
    "CraftsmanCharm": 0.72,
    "NewBuildNest": 0.68,
    "QuietCottage": 0.58,
}

# Small per-criterion jitter so houses are not identical on every criterion.
JITTER = {
    "Price": 0.05,
    "Schools": -0.03,
    "Commute": 0.04,
    "Size": -0.05,
    "Yard": 0.02,
    "Kitchen": -0.04,
    "Neighborhood": 0.03,
    "Noise": -0.02,
    "Light": 0.01,
    "Parking": -0.06,
    "Condition": 0.04,
    "Age": -0.05,
    "Taxes": 0.03,
    "HOA": -0.02,
    "Flood": 0.01,
    "Transit": -0.03,
    "Shops": 0.05,
    "Parks": -0.01,
    "Style": 0.02,
}

SAFETY_SCORES = {
    "MurderHouse": 0.0,
    "HonestHouse": 0.90,
    "BargainBungalow": 0.70,
    "FamilyColonial": 0.80,
    "FixerUpper": 0.55,
    "CondoCentral": 0.75,
    "SuburbanRanch": 0.85,
    "CraftsmanCharm": 0.78,
    "NewBuildNest": 0.82,
    "QuietCottage": 0.88,
}

NETWORK_VETO = """
def interpret(x):
    s = idx["Safety"]
    out = x.copy()
    for i in alts:
        if unscaled_supermatrix[i, s] == 0:
            out[i] = 0.0
    return out
"""

GATED_COMBINE = """
def combine(inputs, raw, weights):
    total = sum(inputs.values())
    safety = float(raw.get("Safety", 0.0))
    gate = 1.0 / (1.0 + math.exp(-(safety - 0.05) / 0.01))
    return total * gate
"""


def _clamp(v: float) -> float:
    return max(0.0, min(1.0, float(v)))


def score(house: str, criterion: str) -> float:
    if criterion == "Safety":
        return SAFETY_SCORES[house]
    base = BASE_SCORES[house]
    if house == "MurderHouse":
        return 1.0
    return _clamp(base + JITTER.get(criterion, 0.0))


def build_base() -> DecisionAPI:
    api = DecisionAPI()
    api.new("Home Purchase — Murder House")
    api.set_subnetwork_mode("v2")
    goal_cl = api.add_cluster("GoalCluster", x=40, y=40)
    goal = api.add_node(goal_cl.id, "Goal")
    crit_cl = api.add_cluster("Criteria", x=280, y=40)
    crit_nodes = {name: api.add_node(crit_cl.id, name) for name in CRITERIA}
    houses = {name: api.add_alternative(name) for name in HOUSES}

    for cnode in crit_nodes.values():
        api.connect(goal.id, cnode.id)
    for cnode in crit_nodes.values():
        for hnode in houses.values():
            api.connect(cnode.id, hnode.id)

    vp = api.decision.view_points[0].id
    # Equal criteria weights.
    gkey = api.decision.root.comparison_key_node_cluster(goal.id, crit_cl.id)
    api.set_comparison_method(gkey, "direct")
    equal = 1.0 / len(CRITERIA)
    api.set_judgment(gkey, vp, {n.id: equal for n in crit_nodes.values()})

    alts_id = api.decision.root.alternatives_cluster().id
    for cname, cnode in crit_nodes.items():
        key = api.decision.root.comparison_key_node_cluster(cnode.id, alts_id)
        api.set_comparison_method(key, "direct")
        api.set_judgment(
            key,
            vp,
            {houses[h].id: score(h, cname) for h in HOUSES},
        )

    # Baseline synthesizer that ignores structures.
    api.add_synthesizer("Baseline", use_structures=False)
    return api, goal, crit_nodes["Safety"]


def save_variant(api: DecisionAPI, name: str) -> Path:
    OUT.mkdir(parents=True, exist_ok=True)
    path = OUT / f"{name}.smanp"
    api.save(path)
    return path


def synthesize_row(api: DecisionAPI, label: str) -> dict[str, float | str]:
    result = api.synthesize()  # Standard uses structures
    baseline = api.synthesize(api.decision.synthesizer_by_name("Baseline").id)
    row: dict[str, float | str] = {"variant": label}
    for h in HOUSES:
        row[f"score_{h}"] = float(result["scores"].get(h, 0.0))
        row[f"base_{h}"] = float(baseline["scores"].get(h, 0.0))
    row["top"] = result["ranks"][0]["name"]
    row["base_top"] = baseline["ranks"][0]["name"]
    row["murder_rank"] = next(
        r["rank"] for r in result["ranks"] if r["name"] == "MurderHouse"
    )
    row["base_murder_rank"] = next(
        r["rank"] for r in baseline["ranks"] if r["name"] == "MurderHouse"
    )
    return row


def main() -> None:
    if OUT.exists():
        shutil.rmtree(OUT)
    OUT.mkdir(parents=True)

    rows: list[dict[str, float | str]] = []

    # S0: plain model (structures unused except Standard with none set).
    api, goal, safety = build_base()
    save_variant(api, "S0-baseline")
    rows.append(synthesize_row(api, "S0-baseline"))

    # S1: network veto interpreter.
    api, goal, safety = build_base()
    api.set_network_interpreter(NETWORK_VETO)
    save_variant(api, "S1-network-veto")
    rows.append(synthesize_row(api, "S1-network-veto"))

    # S2: Safety cut-off (negative control).
    api, goal, safety = build_base()
    api.set_node_interpreter(safety.id, "np.where(x >= 0.05, x, 0)")
    save_variant(api, "S2-safety-cutoff")
    rows.append(synthesize_row(api, "S2-safety-cutoff"))

    # S3a: multiplicative Goal.
    api, goal, safety = build_base()
    api.set_node_combiner(goal.id, COMBINER_MULTIPLICATIVE)
    save_variant(api, "S3a-multiplicative-goal")
    rows.append(synthesize_row(api, "S3a-multiplicative-goal"))

    # S3b: gated custom Goal.
    api, goal, safety = build_base()
    api.set_node_combiner(goal.id, COMBINER_CUSTOM, expr=GATED_COMBINE)
    save_variant(api, "S3b-gated-goal")
    rows.append(synthesize_row(api, "S3b-gated-goal"))

    # Canonical single-file pointer (S1 as the featured solution).
    shutil.copy(OUT / "S1-network-veto.smanp", ROOT / "HomePurchase-MurderHouse.smanp")

    csv_path = OUT / "results.csv"
    fieldnames = list(rows[0].keys())
    with csv_path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)
    print(f"Wrote {len(rows)} variants to {OUT}")
    print(f"Results: {csv_path}")
    for row in rows:
        print(
            f"  {row['variant']}: top={row['top']} murder_rank={row['murder_rank']} "
            f"(baseline top={row['base_top']} murder_rank={row['base_murder_rank']})"
        )


if __name__ == "__main__":
    main()
