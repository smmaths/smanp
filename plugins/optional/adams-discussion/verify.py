"""Run with an installed SMAnp. No AI service or plugin installation is needed."""

from dataclasses import replace
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))
from smanp.plugin import Invalid, Option, PriorityContext, calculate
from adams_discussion.harness import read_reply, request
from adams_discussion.method import Discussion, Settings, revision


def rejects(text):
    try:
        read_reply(ctx, answers, text)
    except (ValueError, Invalid):
        return
    raise AssertionError("Accepted an invalid result")


settings = Settings("Consider the commute.", "What helps?\nWhat gets in the way?")
ctx = PriorityContext(
    "network",
    "travel",
    "A",
    (Option("rail", "Rail"), Option("car", "Car")),
    settings=settings,
)
answers = {"What helps?": "Reliability", "What gets in the way?": "Traffic"}
text = request(ctx, answers)
assert all(
    part in text
    for part in ("Rail", "Car", settings.prompt, *answers, *answers.values())
)
reply = {"revision": revision(ctx, answers), "scores": {"rail": 90, "car": 30}}
result = read_reply(ctx, answers, json.dumps(reply))
payload = {"answers": answers, "result": result}


def priority(context, value):
    return calculate(Discussion(), value, context, settings=vars(context.settings))


assert priority(ctx, payload).priorities == {"rail": 0.75, "car": 0.25}
assert priority(ctx, {"answers": answers}).status == "incomplete"
for changed in (
    replace(ctx, view_point_id="B"),
    replace(ctx, network_id="other"),
    replace(ctx, settings=replace(settings, prompt="New context")),
    replace(ctx, settings=replace(settings, questions="New question?")),
    replace(ctx, options=(Option("rail", "Train"), ctx.options[1])),
):
    assert priority(changed, payload).status == "incomplete"
    assert priority(changed, payload).priorities == {"rail": 0.5, "car": 0.5}
assert (
    priority(ctx, {**payload, "answers": {**answers, "What helps?": "Space"}}).status
    == "incomplete"
)
for scores in (
    {"rail": 1},
    {"rail": 1, "other": 1},
    {"rail": 0, "car": 0},
    *({"rail": 1, "car": n} for n in (-1, 101, True, "1", float("nan"))),
):
    rejects(json.dumps({**reply, "scores": scores}))
rejects('{"revision":"wrong","scores":{"car":30,"rail":90}}')
rejects(json.dumps(reply).replace('"car": 30', '"car": 30, "car": 90'))
print("Discussion scoring, freshness and invalid replies passed")
