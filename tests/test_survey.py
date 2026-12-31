from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import pytest

from smanp.cli.main import main
from smanp.library import DecisionAPI
from smanp.methods import registry
from smanp.survey import (
    ResponseError,
    build_survey,
    import_response,
    load_response,
    structure_fingerprint,
)
from smanp.survey.html import render_html


def make_model() -> DecisionAPI:
    """Plain network using every judgment method that can be elicited."""
    api = DecisionAPI()
    api.new("Fleet")
    api.add_rating_scale("Verbal", {"poor": 0.1, "fair": 0.4, "good": 0.8})
    goal_cl = api.add_cluster("Goal")
    crit_cl = api.add_cluster("Criteria")
    goal = api.add_node(goal_cl.id, "Best fleet", "Pick the fleet to buy.")
    price = api.add_node(crit_cl.id, "Price")
    quality = api.add_node(crit_cl.id, "Quality")
    safety = api.add_node(crit_cl.id, "Safety")
    comfort = api.add_node(crit_cl.id, "Comfort", "How pleasant to ride.")
    alts = [api.add_alternative(n) for n in ("Electric", "Hybrid", "Diesel")]
    for crit in (price, quality, safety, comfort):
        api.connect(goal.id, crit.id)
        for alt in alts:
            api.connect(crit.id, alt.id)
    root = api.decision.root
    api.set_comparison_method(root.comparison_key_node_cluster(price.id, root.alternatives_cluster().id), "direct")
    api.set_comparison_method(root.comparison_key_node_cluster(quality.id, root.alternatives_cluster().id), "ratings")
    api.set_comparison_method(root.comparison_key_node_cluster(safety.id, root.alternatives_cluster().id), "ranking")
    api.set_comparison_method(root.comparison_key_node_cluster(comfort.id, root.alternatives_cluster().id), "ranking-ties")
    return api


def answer_item(item: dict[str, Any]) -> Any:
    """Answer the way the HTML does, one primitive at a time."""
    ids = [o["id"] for o in item["options"]]
    t = item["input"]["type"]
    if t == "pairwise":
        steps = item["input"]["steps"]
        payload = {}
        n = 0
        for i, a in enumerate(ids):
            for b in ids[i + 1 :]:
                payload[f"{a}|{b}"] = steps[n % len(steps)]["value"]
                n += 1
        return payload
    if t == "numbers":
        return {oid: float(i + 1) for i, oid in enumerate(ids)}
    if t == "categories":
        choices = [c["value"] for c in item["input"]["choices"]]
        return {oid: choices[i % len(choices)] for i, oid in enumerate(ids)}
    if t == "order":
        return list(reversed(ids))
    if t == "levels":
        return {oid: 1 + (i % 2) for i, oid in enumerate(ids)}
    raise AssertionError(t)


def make_response(spec: dict[str, Any], name: str = "Ada", viewpoint: str = "Analyst") -> dict[str, Any]:
    return {
        "format": "smanp-response",
        "version": 1,
        "model": spec["model"],
        "participant": {"name": name, "viewpoint": viewpoint},
        "submitted_at": "2026-12-06T18:00:00.000Z",
        "answers": {item["key"]: answer_item(item) for item in spec["items"]},
    }


def test_spec_covers_each_primitive_and_derives_wording() -> None:
    api = make_model()
    spec = build_survey(api)
    types = {i["method"]: i["input"]["type"] for i in spec["items"]}
    assert types == {
        "pairwise": "pairwise",
        "direct": "numbers",
        "ratings": "categories",
        "ranking": "order",
        "ranking-ties": "levels",
    }
    first = spec["items"][0]
    assert first["section"] == "Best fleet"
    assert first["help"] == "Pick the fleet to buy."
    assert first["prompt"] == "With respect to \u201cBest fleet\u201d, how important is each element of \u201cCriteria\u201d?"
    # Navigation hints: the source's cluster and the destination cluster.
    assert (first["group"], first["dest"]) == ("Goal", "Criteria")
    alt_item = next(i for i in spec["items"] if i["method"] == "direct")
    assert (alt_item["group"], alt_item["dest"]) == ("Criteria", "Alternatives")
    assert alt_item["prompt"] == "With respect to \u201cPrice\u201d, how do the alternatives compare?"
    assert alt_item["options"][0]["name"] == "Electric"
    assert next(i for i in spec["items"] if i["method"] == "ratings")["input"]["choices"][0]["value"] == "good"
    # Pairwise answers cover n(n-1)/2 steps from first-dominates to second-dominates.
    steps = first["input"]["steps"]
    assert len(steps) == 17
    assert [s["side"] for s in steps].count("equal") == 1
    assert steps[0]["value"] == 9.0 and steps[-1]["value"] == pytest.approx(1 / 9)


def test_ratings_without_scale_is_skipped() -> None:
    api = make_model()
    api.decision.rating_scales.clear()
    spec = build_survey(api)
    assert "ratings" not in {i["method"] for i in spec["items"]}
    assert any("no participant input" in s["reason"] for s in spec["skipped"])


def test_model_overrides_and_exclusion_persist(tmp_path: Path) -> None:
    api = make_model()
    root = api.decision.root
    goal_key = next(c["key"] for c in root.list_comparisons() if c["label"].startswith("Best fleet"))
    price_key = next(c["key"] for c in root.list_comparisons() if c["label"].startswith("Price"))
    api.set_comparison_survey(goal_key, prompt="What matters most when choosing {model}?")
    api.set_comparison_survey(price_key, ask=False)
    spec = build_survey(api)
    assert spec["items"][0]["prompt"] == "What matters most when choosing Fleet?"
    assert any(s["key"] == price_key and s["reason"] == "excluded by model" for s in spec["skipped"])

    path = tmp_path / "fleet.smanp"
    api.save(path)
    again = DecisionAPI()
    again.open(path)
    assert again.decision.root.comparison_survey[goal_key]["prompt"].startswith("What matters")
    assert build_survey(again)["items"][0]["prompt"] == "What matters most when choosing Fleet?"

    # Clearing the overrides removes the entry entirely.
    api.set_comparison_survey(goal_key, prompt="")
    api.set_comparison_survey(price_key, ask=True)
    assert root.comparison_survey == {}
    with pytest.raises(KeyError):
        api.set_comparison_survey("nc:nope->nope", prompt="x")


def test_wording_does_not_change_fingerprint_but_structure_does() -> None:
    api = make_model()
    before = structure_fingerprint(api)
    key = api.decision.root.list_comparisons()[0]["key"]
    api.set_comparison_survey(key, prompt="Different")
    assert structure_fingerprint(api) == before
    api.set_comparison_method(key, "simplified")
    assert structure_fingerprint(api) != before


def test_round_trip_matches_manual_judgments() -> None:
    api = make_model()
    spec = build_survey(api)
    response = make_response(spec)
    result = import_response(api, response, source="ada.json")
    assert result.view_point_name == "Analyst"
    assert len(result.imported) == len(spec["items"])
    assert result.unanswered == []
    vp = api.decision.view_point_by_name("Analyst")
    assert vp is not None and "Ada" in vp.description

    root = api.decision.root
    for item in spec["items"]:
        method = registry.get(item["method"])
        expected = method.local_priority(
            response["answers"][item["key"]],
            [o["id"] for o in item["options"]],
            rating_scale=api._rating_scale_map(),
        )
        got = api.local_priority(item["key"], vp.id)
        assert root.judgments[item["key"]][vp.id] == response["answers"][item["key"]]
        for oid, value in expected.items():
            assert got[oid] == pytest.approx(value)


def test_participant_name_falls_back_for_viewpoint() -> None:
    api = make_model()
    spec = build_survey(api)
    response = make_response(spec, name="Grace", viewpoint="")
    assert import_response(api, response).view_point_name == "Grace"
    response["participant"] = {"name": "", "viewpoint": ""}
    with pytest.raises(ResponseError):
        import_response(api, response)


def test_conflict_modes() -> None:
    api = make_model()
    spec = build_survey(api)
    import_response(api, make_response(spec))
    with pytest.raises(ResponseError, match="already exists"):
        import_response(api, make_response(spec))

    renamed = import_response(api, make_response(spec), on_conflict="rename")
    assert renamed.view_point_name == "Analyst (2)"

    # Replace keeps one viewpoint and drops answers the new file no longer has.
    partial = make_response(spec)
    keep = spec["items"][0]["key"]
    partial["answers"] = {keep: partial["answers"][keep]}
    count_before = len(api.decision.view_points)
    replaced = import_response(api, partial, on_conflict="replace")
    assert replaced.replaced and len(api.decision.view_points) == count_before
    vp = api.decision.view_point_by_name("Analyst")
    assert vp is not None
    held = [k for k, by_vp in api.decision.root.judgments.items() if vp.id in by_vp]
    assert held == [keep]
    assert len(replaced.unanswered) == len(spec["items"]) - 1


def test_stale_fingerprint_rejected_unless_forced() -> None:
    api = make_model()
    spec = build_survey(api)
    response = make_response(spec)
    gas = api.add_alternative("Gas")  # structure changed after export
    price = next(n for c in api.decision.root.clusters for n in c.nodes if n.name == "Price")
    api.connect(price.id, gas.id)
    with pytest.raises(ResponseError, match="different version"):
        import_response(api, response)
    # Forcing still validates each answer; answers that still fit remain importable.
    forced = import_response(api, response, force=True, dry_run=True)
    assert forced.dry_run


def test_bad_answers_change_nothing() -> None:
    api = make_model()
    spec = build_survey(api)
    names_before = [vp.name for vp in api.decision.view_points]
    cases = []
    r = make_response(spec)
    r["answers"][spec["items"][0]["key"]] = {"x|y": 3.0}  # unknown options
    cases.append(r)
    r = make_response(spec)
    k = spec["items"][0]["key"]
    r["answers"][k] = {p: -2.0 for p in r["answers"][k]}  # non-positive ratio
    cases.append(r)
    r = make_response(spec)
    r["answers"]["nc:ghost->ghost"] = {"a": 1}
    cases.append(r)
    r = make_response(spec)
    ratings_key = next(i["key"] for i in spec["items"] if i["method"] == "ratings")
    r["answers"][ratings_key] = {o["id"]: "stellar" for o in next(i for i in spec["items"] if i["key"] == ratings_key)["options"]}
    cases.append(r)
    r = make_response(spec)
    direct_key = next(i["key"] for i in spec["items"] if i["method"] == "direct")
    r["answers"][direct_key] = {o["id"]: float("inf") for o in next(i for i in spec["items"] if i["key"] == direct_key)["options"]}
    cases.append(r)
    for bad in cases:
        with pytest.raises(ResponseError):
            import_response(api, bad)
    assert [vp.name for vp in api.decision.view_points] == names_before
    assert all(not by_vp for by_vp in api.decision.root.judgments.values())


def test_subnetwork_connection_skipped() -> None:
    api = make_model()
    root = api.decision.root
    api.create_subnetwork(connection_id=root.connections[0].id)
    assert api.has_any_subnetworks()
    spec = build_survey(api)
    assert spec["version"] == 2
    assert len(spec["networks"]) == 2
    assert any("subnetwork" in row["reason"] for row in spec["skipped"])


def test_html_embeds_valid_spec_and_escapes_markup() -> None:
    api = make_model()
    api.add_alternative("</script><b>x</b>")
    spec = build_survey(api)
    page = render_html(spec)
    assert "__SURVEY_JSON__" not in page and "__TITLE__" not in page
    assert page.count("</script>") == 2  # data + code only; none from user text
    embedded = re.search(r'<script id="survey-data" type="application/json">(.*?)</script>', page, re.S)
    assert embedded is not None
    assert json.loads(embedded.group(1)) == spec
    assert "http://" not in page.replace("http://www.w3.org", "") and "https://" not in page


def test_cli_end_to_end(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    api = make_model()
    model = tmp_path / "fleet.smanp"
    api.save(model)
    key = api.decision.root.list_comparisons()[0]["key"]

    assert main(["set-survey", str(model), key, "--prompt", "Pick for {model}", "--help-text", "Be honest"]) == 0
    html = tmp_path / "q.html"
    spec_path = tmp_path / "q.json"
    assert main(["export-survey", str(model), "--html", str(html), "--spec", str(spec_path)]) == 0
    spec = json.loads(spec_path.read_text())
    assert spec["items"][0]["prompt"] == "Pick for Fleet"
    assert spec["items"][0]["help"] == "Be honest"
    assert html.read_text().startswith("<!DOCTYPE html>")

    r1 = tmp_path / "ada.json"
    r2 = tmp_path / "bob.json"
    r1.write_text(json.dumps(make_response(spec, "Ada", "Finance")))
    r2.write_text(json.dumps(make_response(spec, "Bob", "Finance")))  # same viewpoint name
    capsys.readouterr()
    assert main(["import-responses", str(model), str(r1), str(r2)]) == 1  # second conflicts
    out = json.loads(capsys.readouterr().out)
    assert out[0]["imported"] == len(spec["items"]) and "error" in out[1]
    assert main(["import-responses", str(model), str(r2), "--on-conflict", "rename"]) == 0

    again = DecisionAPI()
    again.open(model)
    assert {vp.name for vp in again.decision.view_points} >= {"Finance", "Finance (2)"}


def test_load_response_rejects_other_files(tmp_path: Path) -> None:
    path = tmp_path / "x.json"
    path.write_text(json.dumps({"hello": "world"}))
    with pytest.raises(ResponseError):
        load_response(path)
    path.write_text("not json")
    with pytest.raises(ResponseError):
        load_response(path)


def test_simplified_pairwise_uses_pairwise_primitive_with_code_steps() -> None:
    api = make_model()
    root = api.decision.root
    goal_key = root.list_comparisons()[0]["key"]
    api.set_comparison_method(goal_key, "simplified")
    api.set_prefer_settings(prefer=2.0, strongly_prefer=5.0)

    spec = build_survey(api)
    item = next(i for i in spec["items"] if i["key"] == goal_key)
    assert item["method"] == "simplified"
    assert item["input"]["type"] == "pairwise"
    steps = item["input"]["steps"]
    assert [s["value"] for s in steps] == [2, 1, 0, -1, -2]
    assert [s["side"] for s in steps] == ["first", "first", "equal", "second", "second"]
    assert [s["label"] for s in steps] == ["Strongly", "Moderately", "Equal", "Moderately", "Strongly"]
    assert "ratio" not in item["instructions"].lower()

    # Pair (a, b): first-strongly, first-moderately, equal, ... cycle through the steps.
    ids = [o["id"] for o in item["options"]]
    payload = {}
    n = 0
    for i, a in enumerate(ids):
        for b in ids[i + 1 :]:
            payload[f"{a}|{b}"] = steps[n % len(steps)]["value"]
            n += 1
    response = make_response(spec)
    response["answers"][goal_key] = payload
    result = import_response(api, response)

    vp = api.decision.view_point_by_name("Analyst")
    assert vp is not None and result.imported
    stored = root.judgments[goal_key][vp.id]
    assert stored == payload  # codes are stored as-is, not converted to ratios
    got = api.local_priority(goal_key, vp.id)
    expected = registry.get("simplified").local_priority(
        payload, ids, prefer=2.0, strongly_prefer=5.0
    )
    assert got == pytest.approx(expected)


def test_simplified_pairwise_dominance_direction() -> None:
    """Strongly preferring the first option in every pair makes it the top priority."""
    api = make_model()
    root = api.decision.root
    key = root.list_comparisons()[0]["key"]
    api.set_comparison_method(key, "simplified")
    spec = build_survey(api)
    ids = [o["id"] for o in next(i for i in spec["items"] if i["key"] == key)["options"]]
    payload = {f"{a}|{b}": 2 for i, a in enumerate(ids) for b in ids[i + 1 :]}
    response = make_response(spec)
    response["answers"][key] = payload
    import_response(api, response)
    vp = api.decision.view_point_by_name("Analyst")
    got = api.local_priority(key, vp.id)
    assert max(got, key=got.get) == ids[0]
    assert min(got, key=got.get) == ids[-1]


def make_wide_model(n_alts: int = 6) -> tuple[DecisionAPI, str, list[str]]:
    """One criterion over ``n_alts`` alternatives, so one wide pairwise comparison."""
    api = DecisionAPI()
    api.new("Wide")
    goal_cl = api.add_cluster("Goal")
    goal = api.add_node(goal_cl.id, "Pick one")
    alts = [api.add_alternative(f"Option {i}") for i in range(1, n_alts + 1)]
    for alt in alts:
        api.connect(goal.id, alt.id)
    key = api.decision.root.list_comparisons()[0]["key"]
    return api, key, [a.id for a in alts]


def star_payload(ids: list[str], weights: list[float], ref: int) -> dict[str, float]:
    """Consistent judgments of every option against ``ids[ref]``, in the page's pair order."""
    payload: dict[str, float] = {}
    for i, a in enumerate(ids):
        for j in range(i + 1, len(ids)):
            if i == ref or j == ref:
                payload[f"{a}|{ids[j]}"] = weights[i] / weights[j]
    return payload


def test_spanning_first_is_the_default_above_four_options() -> None:
    api, key, ids = make_wide_model(5)
    spec = build_survey(api)
    inp = spec["items"][0]["input"]
    assert inp["pair_mode"] == "spanning_first"
    assert inp["reference"] == ids[0]

    api4, _, _ = make_wide_model(4)
    assert build_survey(api4)["items"][0]["input"]["pair_mode"] == "full"
    assert "reference" not in build_survey(api4)["items"][0]["input"]


def test_pair_mode_and_reference_overrides() -> None:
    api, key, ids = make_wide_model(6)
    api.set_comparison_survey(key, pair_mode="full")
    assert build_survey(api)["items"][0]["input"]["pair_mode"] == "full"

    api.set_comparison_survey(key, pair_mode="spanning_first", reference="Option 3")
    inp = build_survey(api)["items"][0]["input"]
    assert inp["pair_mode"] == "spanning_first" and inp["reference"] == ids[2]

    api.set_comparison_survey(key, reference=ids[4])  # ids work as well as names
    assert build_survey(api)["items"][0]["input"]["reference"] == ids[4]

    with pytest.raises(ValueError):
        api.set_comparison_survey(key, reference="Nope")
    with pytest.raises(ValueError):
        api.set_comparison_survey(key, pair_mode="sometimes")

    # Empty strings clear the overrides (back to the >4 default).
    api.set_comparison_survey(key, pair_mode="", reference="")
    assert api.decision.root.comparison_survey == {}
    assert build_survey(api)["items"][0]["input"]["pair_mode"] == "spanning_first"

    # Forcing small comparisons into spanning mode is allowed too.
    api3, key3, ids3 = make_wide_model(3)
    api3.set_comparison_survey(key3, pair_mode="spanning_first")
    assert build_survey(api3)["items"][0]["input"]["pair_mode"] == "spanning_first"


@pytest.mark.parametrize("ref", [0, 3])
def test_spanning_set_recovers_consistent_priorities(ref: int) -> None:
    api, key, ids = make_wide_model(6)
    weights = [0.30, 0.22, 0.18, 0.15, 0.10, 0.05]
    spec = build_survey(api)
    payload = star_payload(ids, weights, ref)
    assert len(payload) == len(ids) - 1  # n-1, not n(n-1)/2
    response = make_response(spec)
    response["answers"][key] = payload
    import_response(api, response)
    vp = api.decision.view_point_by_name("Analyst")
    got = api.local_priority(key, vp.id)
    total = sum(weights)
    for oid, w in zip(ids, weights):
        assert got[oid] == pytest.approx(w / total, abs=1e-6)


def test_spanning_set_plus_extra_pairs_is_fine() -> None:
    api, key, ids = make_wide_model(5)
    weights = [0.4, 0.25, 0.15, 0.12, 0.08]
    payload = star_payload(ids, weights, 0)
    payload[f"{ids[1]}|{ids[2]}"] = weights[1] / weights[2]  # one cross-check
    response = make_response(build_survey(api))
    response["answers"][key] = payload
    import_response(api, response)
    vp = api.decision.view_point_by_name("Analyst")
    got = api.local_priority(key, vp.id)
    assert got[ids[0]] == pytest.approx(0.4, abs=1e-6)


def test_disconnected_pairs_are_rejected() -> None:
    api, key, ids = make_wide_model(5)
    spec = build_survey(api)
    bad_sets = [
        {f"{ids[0]}|{ids[1]}": 2.0, f"{ids[2]}|{ids[3]}": 3.0, f"{ids[3]}|{ids[4]}": 2.0},  # two groups
        {f"{ids[0]}|{ids[1]}": 2.0, f"{ids[0]}|{ids[2]}": 3.0},  # options 3, 4 never compared
        {},  # nothing at all
    ]
    for bad in bad_sets:
        response = make_response(spec)
        response["answers"][key] = bad
        with pytest.raises(ResponseError, match="connect every option"):
            import_response(api, response)
    assert api.decision.view_point_by_name("Analyst") is None


def test_simplified_spanning_set_round_trip() -> None:
    api, key, ids = make_wide_model(5)
    api.set_comparison_method(key, "simplified")
    spec = build_survey(api)
    assert spec["items"][0]["input"]["pair_mode"] == "spanning_first"
    payload = {f"{ids[0]}|{ids[j]}": 2 for j in range(1, 5)}  # reference strongly beats all
    response = make_response(spec)
    response["answers"][key] = payload
    import_response(api, response)
    got = api.local_priority(key, api.decision.view_point_by_name("Analyst").id)
    assert max(got, key=got.get) == ids[0]


def test_cli_set_survey_pair_mode(tmp_path: Path) -> None:
    api, key, ids = make_wide_model(6)
    model = tmp_path / "wide.smanp"
    api.save(model)
    assert main(["set-survey", str(model), key, "--pair-mode", "full"]) == 0
    assert main(["set-survey", str(model), key, "--pair-mode", "spanning_first", "--reference", "Option 2"]) == 0
    again = DecisionAPI()
    again.open(model)
    assert again.decision.root.comparison_survey[key] == {"pair_mode": "spanning_first", "reference": ids[1]}
    assert main(["set-survey", str(model), key, "--pair-mode", "default", "--reference", ""]) == 0
    again = DecisionAPI()
    again.open(model)
    assert again.decision.root.comparison_survey == {}


def grouped_response(spec):
    answers = {n["id"]: {} for n in spec["networks"]}
    for item in spec["items"]:
        answers[item["network_id"]][item["key"]] = answer_item(item)
    return dict(make_response(spec), version=2, answers=answers)


@pytest.mark.parametrize("example", ["CarPurchase-BCR", "advanced-synthesis/14-bike-share-docks"])
@pytest.mark.usefixtures("review_example_code")
def test_whole_survey_round_trip(example, tmp_path):
    api = DecisionAPI()
    api.open(Path("examples") / (example + ".smanp"))
    spec = api.build_survey()
    assert spec["version"] == 2
    assert not (api.decision.v1_subnetworks and api.decision.v2_subnetworks)
    response = grouped_response(spec)
    preview = api.import_survey_response(response, dry_run=True)
    assert not preview.unanswered
    result = api.import_survey_response(response)
    assert result.networks == preview.networks
    for nid, group in response["answers"].items():
        for key, payload in group.items():
            assert api.decision.network(nid).judgments[key][result.view_point_id] == payload
    before = api.decision.to_dict()
    last = spec["items"][-1]
    response["answers"][last["network_id"]][last["key"]] = {"bogus": -1}
    with pytest.raises(ResponseError):
        api.import_survey_response(response, on_conflict="replace", force=True)
    assert before == api.decision.to_dict()
    scoped = api.build_survey(network_id=last["network_id"])
    replacement = grouped_response(scoped)
    replacement["answers"][last["network_id"]].clear()
    api.import_survey_response(replacement, on_conflict="replace")
    for nid, group in response["answers"].items():
        for key in group:
            assert (result.view_point_id in api.decision.network(nid).judgments[key]) == (nid != last["network_id"])
    api.set_comparison_survey(last["key"], prompt="Override")
    assert api.build_survey()["items"][-1]["prompt"] == "Override"
    saved = tmp_path / "roundtrip.smanp"
    api.save(saved)
    api.open(saved)
    assert api.build_survey()["model"] == spec["model"]


def test_reject_shared_and_cyclic_links():
    api = DecisionAPI()
    api.open("examples/CarPurchase-BCR.smanp")
    links = api.decision.v1_subnetworks
    a, b, *_ = links
    links[b] = links[a]
    with pytest.raises(ValueError, match="Shared"):
        api.build_survey()
    links[a] = api.decision.root.id
    with pytest.raises(ValueError, match="cycle"):
        api.build_survey()


@pytest.mark.usefixtures("review_example_code")
def test_nested_inversion_and_skipped_feed():
    api = DecisionAPI()
    api.open("examples/advanced-synthesis/14-bike-share-docks.smanp")
    tree = list(api.decision.subnetwork_tree())
    for net, _, _ in tree:
        for cluster in net.clusters:
            for node in cluster.nodes:
                node.is_inverted = False
    def invert(net):
        conn = next(c for c in net.connections if c.id in api.decision.v2_subnetworks)
        net.find_node(conn.source_node_id)[1].is_inverted = True
    invert(tree[0][0])
    assert api.build_survey()["items"][-1]["note"]
    invert(tree[1][0])
    spec = api.build_survey()
    assert "note" not in spec["items"][-1]
    data = grouped_response(spec)
    skipped = next(s for s in spec["skipped"] if "subnetwork" in s["reason"])
    data["answers"][skipped["network_id"]][skipped["key"]] = {}
    with pytest.raises(ResponseError, match="skipped"):
        api.import_survey_response(data, force=True)


@pytest.mark.usefixtures("review_example_code")
def test_scoped_cli_and_stale_options(tmp_path, capsys):
    api = DecisionAPI()
    api.open("examples/advanced-synthesis/14-bike-share-docks.smanp")
    model = tmp_path / "bike.smanp"
    api.save(model)
    spec_path = tmp_path / "spec.json"
    nid = api.build_survey()["networks"][-1]["id"]
    assert main(["export-survey", str(model), "--network", nid, "--spec", str(spec_path)]) == 0
    spec = json.loads(spec_path.read_text())
    assert json.loads(capsys.readouterr().out)["networks"] == {nid: len(spec["items"])}
    response = grouped_response(spec)
    path = tmp_path / "response.json"
    path.write_text(json.dumps(response))
    assert main(["import-responses", str(model), str(path)]) == 0
    assert json.loads(capsys.readouterr().out)[0]["networks"][nid]["answered"] == len(spec["items"])
    response["answers"][nid][spec["items"][0]["key"]]["stale"] = 1
    with pytest.raises(ResponseError, match="current options"):
        api.import_survey_response(response, force=True)


@pytest.mark.usefixtures("review_example_code")
def test_v1_inverted_wording_and_host_deletion():
    api = DecisionAPI()
    api.open("examples/CarPurchase-BCR.smanp")
    spec = api.build_survey()
    costs = next(n for n in spec["networks"] if n["label"] == "Costs")
    item = next(i for i in spec["items"] if i["network_id"] == costs["id"])
    assert item["note"] and "more of this" in item["input"]["pair_question"]
    api.set_comparison_survey(item["key"], pair_question="Custom question")
    updated = next(i for i in api.build_survey()["items"] if i["key"] == item["key"])
    assert updated["input"]["pair_question"] == "Custom question"
    api.open("examples/advanced-synthesis/14-bike-share-docks.smanp")
    conn = next(c for c in api.decision.root.connections if c.id in api.decision.v2_subnetworks)
    api.remove_node(conn.source_node_id)
    assert not api.has_any_subnetworks()
    assert len(api.decision.networks) == 1
