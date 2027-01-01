"""Model-bound operation discovery, conditional updates and desktop ownership."""

import json
import shlex
import subprocess
import sys

import pytest

from smanp.cli.main import main
from smanp.library import DecisionAPI
from smanp.plugins.operations import agent_prompt, invoke
from test_optional_examples import ROOT, _hierarchy, _install

ADAMS = "local.adams-discussion:discussion"
MARKDOWN = "examples.ai-markdown:markdown"


@pytest.fixture(params=[ADAMS, MARKDOWN])
def model(request, tmp_path, monkeypatch):
    monkeypatch.setenv("SMANP_IPC_DIR", str(tmp_path / "ipc"))
    monkeypatch.setattr(
        "smanp.storage.approvals.approval_path", lambda: tmp_path / "approval.db"
    )
    method = request.param
    project = "adams-discussion" if method == ADAMS else "ai-markdown"
    _install(ROOT / project, tmp_path, None)
    api = DecisionAPI()
    key, ids = _hierarchy(api, ("A", "B"))
    vp = api.decision.view_points[0].id
    api.set_comparison_method(key, method)
    if method == ADAMS:
        api.set_comparison_settings(
            key, {"prompt": "Which fits?", "questions": "What matters?"}
        )
        payload = {"answers": {"What matters?": "private answer"}}
        read = "get-discussion"
    else:
        payload = {"markdown": "private answer"}
        read = "get-markdown"
    api.set_judgment(key, vp, payload)
    api.add_view_point("Unanswered")
    api.save(tmp_path / "two choices.smanp")
    return api, method, key, vp, ids, read


def test_discover_and_invoke(model, capsys, monkeypatch):
    api, method, key, vp, ids, read = model
    path = api.path
    original = path.read_bytes()
    package = method.split(":")[0]
    assert main(["plugin", "operations", str(path), package]) == 0
    metadata = json.loads(capsys.readouterr().out)["methods"][0]
    specs = {s["name"]: s for s in metadata["operations"]}
    assert specs[read]["readonly"] and not specs["set-scores"]["readonly"]
    assert specs["set-scores"]["schema"] and specs["set-scores"]["example"]
    prompt = agent_prompt(api, method, all_stale=True)
    assert "private answer" not in prompt
    commands = [
        shlex.split(line)[shlex.split(line).index("plugin") :]
        for line in prompt.splitlines()
        if " plugin invoke " in line
    ]
    get, write = commands
    assert main(get) == 0
    row = json.loads(capsys.readouterr().out)
    assert row["revision"] in write and "private answer" in json.dumps(row["result"])
    assert path.read_bytes() == original
    scores = dict(zip(ids, [1, 3]))
    for bad in (
        {},
        {ids[0]: 1},
        dict.fromkeys(ids, 0),
        {**scores, ids[0]: True},
        {**scores, ids[0]: -1},
    ):
        assert main(write[:-1] + ["--json", json.dumps(bad)]) == 1
        assert path.read_bytes() == original
    import io

    monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps(scores)))
    assert main(write) == 0
    assert json.loads(capsys.readouterr().out)["saved"]
    api.open(path)
    assert api.local_priority(key, vp)[ids[0]] == pytest.approx(0.25)
    assert "plugin invoke" not in agent_prompt(api, method, all_stale=True)
    saved = path.read_bytes()
    assert main(write[:-1] + ["--json", json.dumps(scores)]) == 1
    assert path.read_bytes() == saved


def test_scope_and_revision(model):
    api, method, key, vp, ids, read = model

    def run(name, **params):
        return invoke(api, method, name, key, vp, **params)

    with pytest.raises(ValueError):
        run("prioritize")
    with pytest.raises(ValueError):
        invoke(api, "unrelated.plugin", read, key, vp)
    revision = run(read)["revision"]
    scores = dict.fromkeys(ids, 10)
    with pytest.raises(ValueError):
        run("set-scores", data=scores)
    if method == ADAMS:
        api.set_comparison_settings(
            key, {"prompt": "changed", "questions": "What matters?"}
        )
    else:
        api.set_judgment(key, vp, {"markdown": "changed"})
    with pytest.raises(ValueError, match="stale"):
        run("set-scores", data=scores, expected=revision)
    revision = run(read)["revision"]
    api.decision.root.find_node(ids[0])[1].name = "Renamed"
    with pytest.raises(ValueError, match="stale"):
        run("set-scores", data=scores, expected=revision)


def test_real_window(model, qtbot):
    from smanp.ui.main_window import MainWindow

    api, method, key, vp, ids, read = model
    win = MainWindow()
    qtbot.addWidget(win)
    win.open_path(str(api.path))
    win.show_stage("data")
    win.data_panel.select_comparison(key)

    def cli(*args):
        process = subprocess.Popen(
            [
                sys.executable,
                "-m",
                "smanp.cli.main",
                "plugin",
                "invoke",
                str(api.path),
                method,
                *args,
                "--comparison",
                key,
                "--view-point",
                vp,
            ],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        qtbot.waitUntil(lambda: process.poll() is not None, timeout=30000)
        out, err = process.communicate()
        assert process.returncode == 0, err
        return json.loads(out)

    try:
        for dirty in (False, True):
            if dirty:
                win.api.decision.name = "Unsaved edit"
                win._set_dirty(True)
            before = api.path.read_bytes()
            row = cli(read)
            scores = {ids[0]: 3 if dirty else 1, ids[1]: 1}
            result = cli(
                "set-scores",
                "--expect-revision",
                row["revision"],
                "--json",
                json.dumps(scores),
            )
            assert result["via"] == "smanp-ui" and result["saved"] is not dirty
            assert win.api.local_priority(key, vp)[ids[0]] == pytest.approx(
                0.75 if dirty else 0.5
            )
            assert (api.path.read_bytes() == before) is dirty
            assert win._dirty is dirty
        assert win.api.decision.name == "Unsaved edit"
    finally:
        win._set_dirty(False)
        win._ipc.stop()


def test_refuse_unreachable_owner(model, monkeypatch, capsys):
    from smanp.ipc.client import WindowUnreachable

    api, method, key, vp, _, read = model
    before = api.path.read_bytes()
    monkeypatch.setattr("smanp.cli.main.find_open_window", lambda path: {"port": 1})

    def unavailable(*args):
        raise WindowUnreachable()

    monkeypatch.setattr("smanp.cli.main.call_open_window", unavailable)
    assert (
        main(
            [
                "plugin",
                "invoke",
                str(api.path),
                method,
                read,
                "--comparison",
                key,
                "--view-point",
                vp,
            ]
        )
        == 1
    )
    assert json.loads(capsys.readouterr().err)["code"] == "plugin_window_unreachable"
    assert api.path.read_bytes() == before


def test_input_edits_cannot_bypass_guard(model):
    api, method, key, vp, ids, read = model
    before = api.path.read_bytes()
    injected = {**api.decision.root.judgments[key][vp], "scores": dict.fromkeys(ids, 1)}
    assert main(["set-judgment", str(api.path), key, vp, json.dumps(injected)]) == 1
    assert api.path.read_bytes() == before


def test_scoped_batch_across_networks(tmp_path):
    _install(ROOT / "ai-markdown", tmp_path, None)
    api = DecisionAPI()
    first_key, ids = _hierarchy(api, ("A", "B"))
    other = DecisionAPI()
    second_key, _ = _hierarchy(other, ("C", "D"))
    second = other.decision.root
    api.decision.networks[second.id] = second
    ann = api.decision.view_points[0]
    ann.name = "Ann"
    ben = api.add_view_point("Ben")
    expected = set()
    for net, key in ((api.decision.root, first_key), (second, second_key)):
        api.set_comparison_method(key, MARKDOWN, network_id=net.id)
        for vp in (ann, ben):
            payload = {"markdown": f"Private {vp.name} in {net.id}"}
            api.set_judgment(key, vp.id, payload, network_id=net.id)
            expected.add((net.id, key, vp.id))
    api.save(tmp_path / "batch")

    def scopes(**kwargs):
        prompt = agent_prompt(api, MARKDOWN, **kwargs)
        assert "Private" not in prompt
        commands = [shlex.split(line) for line in prompt.splitlines() if " get-markdown " in line]
        return {tuple(command[command.index(flag) + 1]
                      for flag in ("--network", "--comparison", "--view-point"))
                for command in commands}

    root = api.decision.root.id
    assert scopes(network=root, comparison=first_key, view_point=ann.id) == {(root, first_key, ann.id)}
    assert scopes(all_stale=True) == expected
    row = invoke(api, MARKDOWN, "get-markdown", first_key, ann.id, network=root)
    invoke(api, MARKDOWN, "set-scores", first_key, ann.id, network=root,
           data=dict.fromkeys(ids, 1), expected=row["revision"])
    assert scopes(all_stale=True) == expected - {(root, first_key, ann.id)}
