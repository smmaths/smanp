from __future__ import annotations

from pathlib import Path

from smanp.agent_skills import install_skill, list_skills
from smanp.plans import apply_plan, load_plan, render_brief_html, validate_plan
from smanp.plans.paths import design_corpus_root

EXAMPLE = (
    design_corpus_root() / "examples" / "car-purchase-bcr.plan.yaml"
)


def test_example_plan_validates() -> None:
    plan = load_plan(EXAMPLE)
    assert validate_plan(plan) == []


def test_render_brief_contains_axes_and_embedded_plan() -> None:
    plan = load_plan(EXAMPLE)
    html = render_brief_html(plan)
    assert "form:" in html
    assert "hierarchy" in html
    assert "merits:" in html
    assert "feedback:" not in html  # omitted when feedback=none
    assert 'id="plan"' in html
    assert "Car Purchase BCR" in html
    assert "Download edited plan" in html
    assert "Influence sketch" in html
    assert "Synthesis formula" in html


def test_old_complexity_tier_rejected() -> None:
    plan = load_plan(EXAMPLE)
    plan = dict(plan)
    fw = dict(plan["framework"])
    fw.pop("model_form", None)
    fw.pop("feedback", None)
    fw["complexity_tier"] = "complex_hierarchy"
    plan["framework"] = fw
    errs = validate_plan(plan)
    assert any("complexity_tier" in e for e in errs)


def test_hierarchy_forbids_feedback() -> None:
    plan = load_plan(EXAMPLE)
    plan = dict(plan)
    fw = dict(plan["framework"])
    fw["feedback"] = "alternative"
    plan["framework"] = fw
    errs = validate_plan(plan)
    assert any("hierarchy requires feedback=none" in e for e in errs)


def test_apply_plan_builds_bcr_skeleton(tmp_path: Path) -> None:
    plan = load_plan(EXAMPLE)
    out = tmp_path / "car.smanp"
    api = apply_plan(plan, out, force=True)
    assert out.exists()
    assert api.decision.name == "Car Purchase BCR"
    assert api.decision.subnetwork_mode == "v1"
    assert any(vp.name == "Decision maker" for vp in api.decision.view_points)
    assert any(s.name == "BCR Ideal" for s in api.list_synthesizers())
    # Leaf alternatives present
    leaves = api.v1_leaf_network_ids()
    assert len(leaves) == 3
    leaf = api.decision.network(leaves[0])
    names = [n.name for n in leaf.alternatives_cluster().nodes]
    assert set(names) == {"American", "European", "Japanese"}


def test_list_and_install_agent_skills(tmp_path: Path) -> None:
    skills = list_skills()
    assert any(s["id"] == "design-decision-model" for s in skills)
    cursor_skills = list_skills(target="cursor")
    assert any(s["id"] == "design-decision-model" for s in cursor_skills)
    written = install_skill(
        "design-decision-model",
        target="cursor",
        directory=tmp_path,
        force=True,
    )
    assert any(p.name == "SKILL.md" for p in written)
    assert (tmp_path / "design-decision-model" / "SKILL.md").is_file()
    written_g = install_skill(
        "design-decision-model",
        target="generic",
        directory=tmp_path / "generic-root",
        force=True,
    )
    assert any(p.name == "AGENT.md" for p in written_g)


def test_cli_validate_render(tmp_path: Path) -> None:
    from smanp.cli.main import main

    out = tmp_path / "brief.html"
    assert main(["validate-plan", str(EXAMPLE)]) == 0
    assert main(["render-plan", str(EXAMPLE), "-o", str(out)]) == 0
    assert out.is_file()
    assert "id=\"plan\"" in out.read_text(encoding="utf-8")
