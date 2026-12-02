"""Fill direct local priorities from view-point definitions. No copied judgments."""

from __future__ import annotations

import json
from pathlib import Path

from smanp.library import DecisionAPI

PACKAGE = Path("examples/big-burger-guidance-test/run-3/BigBurger-viewpoints.smanp")
CHAINS = ("McDonald's", "Burger King", "Wendy's")

# Multipliers. Missing names stay at 1. Chain vectors are relative share stories
# read off the view-point sentences in decision-context.md, not off BigBurger-v2.
PROFILES: dict[str, dict] = {
    "Default": {
        "clusters": {},
        "nodes": {},
        "chains": {"McDonald's": 0.45, "Burger King": 0.30, "Wendy's": 0.25},
    },
    "Marketing Director": {
        "clusters": {"Marketing Mix": 5},
        "nodes": {"Price": 4, "Product": 4, "Location": 4, "Deals": 4},
        "chains": {"McDonald's": 0.55, "Burger King": 0.28, "Wendy's": 0.17},
    },
    "Operations Manager": {
        "clusters": {"Traits": 5, "Public Health": 3},
        "nodes": {
            "Speed of Service": 4,
            "Drive Through": 4,
            "Personnel": 4,
            "Site": 4,
        },
        "chains": {"McDonald's": 0.40, "Burger King": 0.25, "Wendy's": 0.35},
    },
    "Franchisee": {
        "clusters": {"Indirect Competitors": 4, "Marketing Mix": 3, "Time Horizon": 3},
        "nodes": {
            "Deals": 4,
            "Location": 4,
            "Short Term": 4,
            "Subs": 3,
            "Chicken": 3,
            "Pizza": 3,
            "Mexican": 3,
            "Chinese": 3,
            "Steak": 3,
            "Diners": 3,
        },
        "chains": {"McDonald's": 0.50, "Burger King": 0.30, "Wendy's": 0.20},
    },
    "Consumer Advocate": {
        "clusters": {"Contemporary Issues": 5, "Customer Group": 3},
        "nodes": {
            "Nutrition": 4,
            "Over Packaging": 4,
            "Recycling": 3,
            "Waste Disposal": 3,
            "Family": 4,
            "Student": 4,
        },
        "chains": {"McDonald's": 0.32, "Burger King": 0.24, "Wendy's": 0.44},
    },
    "Public Health Expert": {
        "clusters": {"Public Health": 5, "Contemporary Issues": 2},
        "nodes": {"Food": 5, "Personnel": 4, "Site": 4, "Nutrition": 2},
        "chains": {"McDonald's": 0.33, "Burger King": 0.25, "Wendy's": 0.42},
    },
    "Sustainability Officer": {
        "clusters": {"Contemporary Issues": 5},
        "nodes": {"Recycling": 5, "Waste Disposal": 5, "Over Packaging": 5},
        "chains": {"McDonald's": 0.34, "Burger King": 0.28, "Wendy's": 0.38},
    },
    "Foodie": {
        "clusters": {"Marketing Mix": 3, "Traits": 3, "Indirect Competitors": 3},
        "nodes": {"Product": 5, "Seating": 4, "Chicken": 4, "Pizza": 4},
        "chains": {"McDonald's": 0.22, "Burger King": 0.36, "Wendy's": 0.42},
    },
    "Customizer": {
        "clusters": {"Traits": 4, "Marketing Mix": 3},
        "nodes": {"Delivery": 5, "Deals": 4},
        "chains": {"McDonald's": 0.48, "Burger King": 0.22, "Wendy's": 0.30},
    },
}


def main() -> None:
    api = DecisionAPI()
    api.open(PACKAGE)
    net = api.decision.network(api.decision.root.id)
    id_name: dict[str, str] = {}
    for cluster in net.clusters:
        id_name[cluster.id] = cluster.name
        for node in cluster.nodes:
            id_name[node.id] = node.name

    vp_ids = {vp.name: vp.id for vp in api.decision.view_points}
    missing = [name for name in PROFILES if name not in vp_ids]
    if missing:
        raise SystemExit(f"Missing view points: {missing}")

    net.judgments = {}
    written = 0
    for comp in net.list_comparisons():
        key = comp["key"]
        options = api.comparison_options(api.decision.root.id, key)
        api.set_comparison_method(key, "direct")
        names = [id_name[oid] for oid in options]
        chain_set = set(CHAINS)
        for vp_name, profile in PROFILES.items():
            if chain_set.issuperset(names) and names:
                raw = {oid: float(profile["chains"][id_name[oid]]) for oid in options}
            else:
                raw = {}
                for oid in options:
                    name = id_name[oid]
                    raw[oid] = float(profile["clusters"].get(name, profile["nodes"].get(name, 1.0)))
            api.set_judgment(key, vp_ids[vp_name], raw)
            written += 1

    # One synthesizer per view point, plus the locked Standard average.
    existing = {s.name for s in api.list_synthesizers()}
    for vp_name, vp_id in vp_ids.items():
        label = f"{vp_name} only"
        if label not in existing:
            api.add_synthesizer(label, view_point_ids=[vp_id])

    api.save(PACKAGE)

    src = DecisionAPI()
    src.open("examples/BigBurger-v2.smanp")
    report: dict = {"guided_by_viewpoint": {}, "original_v2": {}}
    for syn in api.list_synthesizers():
        result = api.synthesize(syn.id)
        report["guided_by_viewpoint"][syn.name] = result["scores"]
    for syn in src.list_synthesizers():
        if syn.name in ("Standard", "Default only"):
            report["original_v2"][syn.name] = src.synthesize(syn.id)["scores"]
    report["judgment_slots"] = written
    report["method"] = "direct"
    out = Path("examples/big-burger-guidance-test/run-3/synthesis-comparison.json")
    out.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
