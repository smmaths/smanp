"""A1 regression boundary for the current built-ins, independent of plugin APIs."""

import json
import re

import pytest

from smanp.library import DecisionAPI
from smanp.survey import build_survey, import_response
from smanp.survey.html import render_html


@pytest.mark.parametrize(
    "method, primitive, weights",
    [
        ("pairwise", "pairwise", (3, 1, 1)),
        ("simplified", "pairwise", (3, 1, 1)),
        ("direct", "numbers", (2, 3, 5)),
        ("ratings", "categories", (1, 4, 8)),
        ("ranking", "order", (2, 1, 3)),
        ("ranking-ties", "levels", (2, 1, 2)),
    ],
)
def test_survey_to_synthesis(method, primitive, weights):
    """In a one-level hierarchy local priorities are the final alternative scores."""
    api = DecisionAPI()
    api.new("Fleet")
    api.add_rating_scale("Verbal", {"poor": 0.1, "fair": 0.4, "good": 0.8})
    goal = api.add_node(api.add_cluster("Goal").id, "Choose")
    names = ("Electric", "Hybrid", "Diesel")
    ids = [api.add_alternative(name).id for name in names]
    for option in ids:
        api.connect(goal.id, option)
    root = api.decision.root
    key = root.comparison_key_node_cluster(goal.id, root.alternatives_cluster().id)
    api.set_comparison_method(key, method)

    page = render_html(build_survey(api))
    match = re.search(r'<script id="survey-data" type="application/json">(.*?)</script>', page, re.S)
    assert match
    survey = json.loads(match.group(1))
    (item,) = survey["items"]
    assert (item["key"], item["method"], item["input"]["type"]) == (key, method, primitive)
    assert [option["id"] for option in item["options"]] == ids

    a, b, c = ids
    answer = {
        "pairwise": {f"{a}|{b}": 3, f"{a}|{c}": 3, f"{b}|{c}": 1},
        "simplified": {f"{a}|{b}": 1, f"{a}|{c}": 1, f"{b}|{c}": 0},
        "direct": {a: 2, b: 3, c: 5},
        "ratings": {a: "poor", b: "fair", c: "good"},
        "ranking": [c, a, b],
        "ranking-ties": {a: 1, b: 2, c: 1},
    }[method]
    response = {
        "format": "smanp-response",
        "version": 1,
        "model": survey["model"],
        "participant": {"name": "Ada", "viewpoint": "Analyst"},
        "answers": {key: answer},
    }
    import_response(api, response, source="ada.json")
    vp = api.decision.view_point_by_name("Analyst")
    assert vp is not None
    assert root.judgments[key][vp.id] == answer
    expected = [weight / sum(weights) for weight in weights]
    assert api.local_priority(key, vp.id) == pytest.approx(dict(zip(ids, expected)))
    # Exclude the unanswered Default view point.
    result = api.synthesize_preview(view_point_ids=[vp.id])
    assert result["scores"] == pytest.approx(dict(zip(names, expected)))
