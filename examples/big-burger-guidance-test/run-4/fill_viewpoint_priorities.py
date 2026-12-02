"""Fill direct local priorities as of 1999. No copied judgments."""

from __future__ import annotations

import json
from pathlib import Path

from smanp.library import DecisionAPI

PACKAGE = Path("examples/big-burger-guidance-test/run-4/BigBurger-1999.smanp")
CHAINS = ("McDonald's", "Burger King", "Wendy's")

# 1999 data year. Missing names stay at 1. Every chain story keeps
# McDonald's > Burger King > Wendy's. Delivery is not boosted.
PROFILES: dict[str, dict] = {
    "Default": {
        "clusters": {},
        "nodes": {},
        "chains": {"McDonald's": 0.55, "Burger King": 0.27, "Wendy's": 0.18},
    },
    "Marketing Director": {
        "clusters": {"Marketing Mix": 5},
        "nodes": {"Price": 4, "Product": 3, "Location": 5, "Deals": 4},
        "chains": {"McDonald's": 0.62, "Burger King": 0.24, "Wendy's": 0.14},
    },
    "Operations Manager": {
        "clusters": {"Traits": 5, "Public Health": 2},
        "nodes": {"Speed of Service": 4, "Drive Through": 5, "Personnel": 3, "Site": 3},
        "chains": {"McDonald's": 0.52, "Burger King": 0.26, "Wendy's": 0.22},
    },
    "Franchisee": {
        "clusters": {"Indirect Competitors": 4, "Marketing Mix": 4, "Time Horizon": 3},
        "nodes": {
            "Deals": 5,
            "Location": 5,
            "Price": 4,
            "Short Term": 4,
            "Subs": 3,
            "Chicken": 3,
            "Pizza": 3,
            "Mexican": 3,
            "Chinese": 3,
            "Steak": 3,
            "Diners": 3,
        },
        "chains": {"McDonald's": 0.58, "Burger King": 0.26, "Wendy's": 0.16},
    },
    "Consumer Advocate": {
        "clusters": {"Contemporary Issues": 3, "Customer Group": 3},
        "nodes": {"Nutrition": 3, "Family": 4, "Student": 3, "Over Packaging": 2},
        "chains": {"McDonald's": 0.48, "Burger King": 0.28, "Wendy's": 0.24},
    },
    "Public Health Expert": {
        "clusters": {"Public Health": 4},
        "nodes": {"Food": 4, "Personnel": 4, "Site": 4},
        "chains": {"McDonald's": 0.50, "Burger King": 0.27, "Wendy's": 0.23},
    },
    "Sustainability Officer": {
        "clusters": {"Contemporary Issues": 2},
        "nodes": {"Recycling": 2, "Waste Disposal": 2, "Over Packaging": 2},
        "chains": {"McDonald's": 0.52, "Burger King": 0.27, "Wendy's": 0.21},
    },
    "Foodie": {
        "clusters": {"Marketing Mix": 3, "Traits": 2, "Indirect Competitors": 2},
        "nodes": {"Product": 4, "Seating": 2, "Chicken": 3, "Pizza": 3},
        "chains": {"McDonald's": 0.42, "Burger King": 0.30, "Wendy's": 0.28},
    },
    "Customizer": {
        "clusters": {"Marketing Mix": 3},
        "nodes": {"Product": 3, "Deals": 3},
        "chains": {"McDonald's": 0.46, "Burger King": 0.34, "Wendy's": 0.20},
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

    note = (
        "\n\n## Data year\n"
        "Local priorities are direct scores as of 1999, from the view-point definitions. "
        "They are not copied from a published pairwise table. "
        "Assumption: McDonald's led Burger King, which led Wendy's; "
        "share moved mainly through locations, price, deals, and drive-through."
    )
    api.set_context_markdown(api.get_context_markdown() + note)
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
    report["data_year"] = 1999
    out = Path("examples/big-burger-guidance-test/run-4/synthesis-comparison.json")
    out.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
