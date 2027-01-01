"""Reproduce the sample model in an isolated profile with the installed wheel."""

import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "src"))

PROMPT = (
    "Choose a weekday commute that best fits the respondent's daily life. "
    "These are four hypothetical door-to-door options for the same trip. "
    "Prioritize non-negotiable needs, then preferences. Compare cost, timing, "
    "accessibility, family duties and enjoyment only as relevant to this person. "
    "Rate each option independently: 0 means impossible, 25 poor, 50 workable "
    "with compromises, 75 good and 100 ideal. Scores need not add to 100."
)
QUESTIONS = [
    "Walk me through a typical weekday. What times or commitments are fixed?",
    "What limits do you face on money, energy, mobility or what you carry?",
    "What would make that part of your day feel worthwhile?",
]
OPTIONS = {
    "Bicycle": "30 minutes on a protected path. $8 a month. Available anytime. Outdoor exercise, small pannier, no passenger seat.",
    "Express train": "25 minutes including a 10-minute walk. $145 a month. Runs 6 am to 10 pm every 15 minutes. Reliable, quiet seats and Wi-Fi. No daycare stop.",
    "Electric car": "20 to 55 minutes in traffic. $420 a month including parking. Available anytime. Door-to-door, child seat, flexible stops, ample cargo.",
    "Local bus": "48 minutes. $28 a month. Runs 5 am to midnight every 20 minutes. Sheltered stop at the door, step-free boarding, crowded, one bag allowed. No daycare stop.",
}
PEOPLE = {
    "Maya — active mornings": [
        "I start at 9 and can arrive half an hour either way. I live alone and can shower at work.",
        "I am healthy, carry only a lunch and have about $160 a month available. I already own a bicycle.",
        "I miss outdoor exercise. I want to get a workout in without a separate trip, even when it rains.",
    ],
    "Elliot — quiet focus": [
        "My first call is at 8:30 sharp. I leave home at 8 and cannot leave earlier.",
        "My employer covers up to $180 a month. I am fine walking and carry a laptop.",
        "I need a predictable arrival and at least ten quiet minutes online to read my notes before the call.",
    ],
    "Jordan — overnight caregiver": [
        "I finish work at 2 am and must pick up my preschooler at a caregiver's house on the way home.",
        "I carry equipment and a child seat is essential. I can budget $500 per month.",
        "I want the freedom to leave immediately and keep my child warm and safe. Cost is secondary.",
    ],
    "Sam — limited mobility": [
        "My shift is 11 am to 4 pm. I can allow an hour each way, even longer if needed.",
        "I have a firm $35 monthly limit. I cannot pedal or walk more than two minutes. I carry one light bag.",
        "I want a sheltered place to wait and step-free boarding. Crowds do not bother me.",
    ],
    "Riley — flexible generalist": [
        "I work three days each week, normally 10 to 6. I choose my start time and have no pickups.",
        "I can comfortably afford any of the options. I travel light, am fit and have no accessibility restrictions.",
        "I like variety. Fresh air, a little time to read or personal space are all pleasant. I prefer a shorter trip but have no hard requirements.",
    ],
}


def build(out):
    from smanp.library import DecisionAPI
    from smanp.plugin import Option, PriorityContext
    from smanp.plugins.build import build_plugin
    from smanp.plugins.check import check_target
    from smanp.plugins.store import PluginStore
    from smanp.storage.inspection import inspect_artifact
    from adams_discussion.method import Settings
    from adams_discussion.harness import request

    out.mkdir(exist_ok=True, parents=True)
    archive = build_plugin(ROOT, out / "local.adams-discussion-0.2.0.smanpplugin")
    for target in (ROOT, archive):
        check = check_target(target)
        assert check["ok"], check
    artifact = inspect_artifact(archive)
    print("Static checks passed", artifact.digest)
    PluginStore().install(archive, digest=artifact.digest)
    api = DecisionAPI()
    api.new("Morning commute")
    criterion = api.add_node(api.add_cluster("Criterion").id, "Fit for daily life")
    nodes = [
        api.add_alternative(name, description) for name, description in OPTIONS.items()
    ]
    for node in nodes:
        api.connect(criterion.id, node.id)
    net = api.decision.root
    key = net.comparison_key_node_cluster(criterion.id, net.alternatives_cluster().id)
    api.set_comparison_method(key, "local.adams-discussion:discussion")
    settings = Settings(PROMPT, "\n".join(QUESTIONS))
    api.set_comparison_settings(key, vars(settings))
    for i, (name, texts) in enumerate(PEOPLE.items()):
        vp = (
            api.add_view_point(name)
            if i
            else api.update_view_point(api.decision.view_points[0].id, name=name)
        )
        answers = dict(zip(QUESTIONS, texts, strict=True))
        api.set_judgment(key, vp.id, {"answers": answers})
        ctx = PriorityContext(
            net.id,
            key,
            vp.id,
            tuple(Option(n.id, n.name, n.description) for n in nodes),
            source=Option(criterion.id, criterion.name, criterion.description),
            settings=settings,
        )
        (out / f"request-{i + 1}.txt").write_text(
            request(ctx, answers), encoding="utf-8"
        )
    api.save(out / "unscored.smanp")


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
        build(Path(sys.argv[1]).resolve())
