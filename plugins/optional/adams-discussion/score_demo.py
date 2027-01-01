"""Replay the five external AI judgments for this example only, using their original requests."""

import json
import math
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

# Each row follows the four named options in the request. These are manual AI
# judgments for these particular answers, never defaults for the plugin.
JUDGMENTS = [
    (
        [100, 40, 0, 20],
        "Maya wants a workout. The train includes some walking. The car exceeds her budget.",
    ),
    (
        [10, 95, 5, 0],
        "Elliot needs a quiet connection before a fixed call. The train provides Wi-Fi and a reliable trip. The bus is too slow.",
    ),
    (
        [0, 0, 95, 0],
        "Jordan needs a child seat and a 2 am pickup. Only the car satisfies both requirements.",
    ),
    (
        [0, 0, 0, 95],
        "Sam needs step-free access near home for at most $35. Only the bus qualifies.",
    ),
    (
        [85, 90, 75, 60],
        "Riley values variety. The train is quick and predictable, cycling offers fresh air, driving offers privacy and the bus takes longer.",
    ),
]


def score(out):
    from smanp.library import DecisionAPI
    from smanp.storage.inspection import inspect_artifact
    from smanp.storage.review import trust_digest

    path = out / "unscored.smanp"
    archive = out / "local.adams-discussion-0.2.0.smanpplugin"
    digest = inspect_artifact(archive).digest
    trust_digest(path, digest)
    api = DecisionAPI()
    api.open(path)
    net = api.decision.root
    (key,) = net.comparison_methods
    notes = [
        "# Morning commute",
        "In Prioritization Data select Fit for daily life → Alternatives. Switch viewpoints to compare answers and priorities.",
        "These fictional profiles share the same three questions. The AI assessed fit on a 0–100 scale. SMAnp normalizes each row separately. These notes document the original example only.",
    ]
    for i, (vp, (scores, reason)) in enumerate(
        zip(api.decision.view_points, JUDGMENTS, strict=True), 1
    ):
        request = (out / f"request-{i}.txt").read_text(encoding="utf-8")
        data = json.JSONDecoder().raw_decode(request[request.index("{") :])[0]
        assert [o["name"] for o in data["alternatives"]] == [
            "Bicycle",
            "Express train",
            "Electric car",
            "Local bus",
        ]
        result = json.loads(request[request.rindex("\n{") :])
        result["scores"] = dict(zip(result["scores"], scores, strict=True))
        (out / f"reply-{i}.json").write_text(
            json.dumps(result, indent=2), encoding="utf-8"
        )
        answers = net.judgments[key][vp.id]["answers"]
        api.set_judgment(key, vp.id, {"answers": answers, "result": result})
        weights = api.local_priority(key, vp.id)
        assert all(
            math.isclose(weights[k], v / sum(scores))
            for k, v in result["scores"].items()
        )
        values = ", ".join(
            f"{o['name']} {weights[o['id']]:.1%}" for o in data["alternatives"]
        )
        print(vp.name, values)
        notes.extend(["## " + vp.name, reason, values])
    api.set_context_markdown("\n\n".join(notes))
    print("Combined", api.synthesize()["scores"])
    final = api.save(out / "Morning commute.smanp")
    trust_digest(final, digest)
    check = DecisionAPI()
    check.open(final)
    assert check.synthesize()["scores"] == api.synthesize()["scores"]


if __name__ == "__main__":
    with TemporaryDirectory() as temp:
        for var in (
            "HOME",
            "USERPROFILE",
            "LOCALAPPDATA",
            "XDG_CONFIG_HOME",
            "MPLCONFIGDIR",
        ):
            os.environ[var] = temp
        score(Path(sys.argv[1]).resolve())
