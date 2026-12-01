from __future__ import annotations

from pathlib import Path

import pytest

from smanp.cli.main import main
from smanp.library import DecisionAPI
from smanp.sdmod_import import import_sdmod_file

REPO = Path(__file__).resolve().parents[1]
SDMOD_DIR = REPO / "examples" / "SuperDecisions"
SDMOD_FILES = sorted(SDMOD_DIR.glob("*.sdmod"))


@pytest.mark.parametrize("path", SDMOD_FILES, ids=[p.name for p in SDMOD_FILES])
def test_import_every_sdmod_fixture(path: Path) -> None:
    result = import_sdmod_file(path)
    assert result.decision.name == path.stem
    assert result.decision.subnetwork_mode == "v1"
    assert result.decision.root.clusters
    # Every import should produce a usable DecisionAPI handle
    api = DecisionAPI()
    warnings = api.import_sdmod(path)
    assert api.path is None
    assert api.decision.subnetwork_mode == "v1"
    assert isinstance(warnings, list)


def _counts(decision) -> dict[str, int]:
    root = decision.root
    return {
        "clusters": len(root.clusters),
        "nodes": sum(len(c.nodes) for c in root.clusters),
        "connections": len(root.connections),
        "judgments": len(root.judgments),
        "networks": len(decision.networks),
        "v1": len(decision.v1_subnetworks),
    }


def test_car_golden() -> None:
    r = import_sdmod_file(SDMOD_DIR / "Car.sdmod")
    c = _counts(r.decision)
    assert c == {
        "clusters": 3,
        "nodes": 8,
        "connections": 5,
        "judgments": 5,
        "networks": 1,
        "v1": 0,
    }
    names = {n.name for cl in r.decision.root.clusters for n in cl.nodes}
    assert "Goal Node" in names
    assert "1Acura TL" in names


def test_hamburger_golden() -> None:
    r = import_sdmod_file(SDMOD_DIR / "Hamburger.sdmod")
    c = _counts(r.decision)
    assert c["clusters"] == 4
    assert c["nodes"] == 17
    assert c["judgments"] >= 40
    assert c["networks"] == 1


def test_web_browser_benefits_golden() -> None:
    r = import_sdmod_file(SDMOD_DIR / "WebBrowser_Benefits.sdmod")
    c = _counts(r.decision)
    assert c["networks"] == 3
    assert c["v1"] == 2
    assert c["clusters"] == 3
    hosts = []
    for nid in r.decision.v1_subnetworks:
        for net in r.decision.networks.values():
            try:
                _, node = net.find_node(nid)
                hosts.append(node.name)
                break
            except KeyError:
                continue
    assert "Personal" in hosts
    assert "Professional" in hosts


def test_best_web_browser_formula_and_invert() -> None:
    r = import_sdmod_file(SDMOD_DIR / "Best_web_browser_StrategicRatings.sdmod")
    assert r.decision.v1_subnetworks
    inverted = []
    for nid, cid in r.decision.v1_subnetworks.items():
        child = r.decision.network(cid)
        if not child.is_inverted:
            continue
        for net in r.decision.networks.values():
            try:
                _, node = net.find_node(nid)
                inverted.append(node.name)
                break
            except KeyError:
                continue
    assert set(inverted) == {"3.Costs", "4.Risks"}
    syns = [s for s in r.decision.synthesizers if not s.locked]
    assert syns
    syn = syns[0]
    assert syn.formula_kind == "additive"
    assert syn.formula_binding == "multiply"
    assert syn.formula_invert_mode == "normal"
    assert "1.Benefits" in syn.formula_expr
    assert "3.Costs" in syn.formula_expr
    assert "-" not in syn.formula_expr  # Rule A: polarity on is_inverted


def test_nmd_formula_invert() -> None:
    r = import_sdmod_file(
        SDMOD_DIR / "National Missile Defense test Smart with Rate 30.sdmod"
    )
    inverted = []
    for nid, cid in r.decision.v1_subnetworks.items():
        child = r.decision.network(cid)
        if not child.is_inverted:
            continue
        for net in r.decision.networks.values():
            try:
                _, node = net.find_node(nid)
                inverted.append(node.name)
                break
            except KeyError:
                continue
    assert "Costs" in inverted
    assert "Risks" in inverted
    syns = [s for s in r.decision.synthesizers if not s.locked]
    assert syns
    assert syns[0].formula_kind == "additive"
    assert "Benefits" in syns[0].formula_expr


def test_ratings_lunch_golden() -> None:
    r = import_sdmod_file(SDMOD_DIR / "Ratings Lunch.sdmod")
    c = _counts(r.decision)
    assert c["clusters"] == 3
    assert c["nodes"] == 5
    assert c["judgments"] >= 1
    # Raw ratings blob preserved for audit
    titles = [d.title for d in r.decision.documents]
    assert any("ratings" in t.lower() for t in titles)


def test_cli_import_sdmod(tmp_path: Path) -> None:
    src = SDMOD_DIR / "Car.sdmod"
    dest = tmp_path / "car-imported.smanp"
    assert main(["import-sdmod", str(src), "--out", str(dest)]) == 0
    assert dest.exists()
    api = DecisionAPI()
    api.open(dest)
    assert api.decision.subnetwork_mode == "v1"
    assert len(api.decision.root.clusters) == 3
