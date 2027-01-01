"""Run with python -I -B against a wheel, without an editable checkout."""

import math
import os
from pathlib import Path
import platform
import sys
from tempfile import TemporaryDirectory
from uuid import uuid4
from zipfile import ZipFile


def profile(root):
    root.mkdir()
    for name in ("HOME", "USERPROFILE", "LOCALAPPDATA", "XDG_CONFIG_HOME", "MPLCONFIGDIR"):
        os.environ[name] = str(root)


def verify(work):
    profile(work / "author")
    import smanp
    from smanp.agent_skills.catalog import install_skill
    from smanp.cli.main import _plugin_examples
    from smanp.library import DecisionAPI
    from smanp.plugins.build import build_plugin
    from smanp.plugins.store import PluginStore
    from smanp.storage.gate import GateError
    from smanp.storage.inspection import inspect_artifact
    from smanp.storage.review import trust_digest

    assert Path(smanp.__file__).resolve().is_relative_to(Path(sys.prefix).resolve())
    if os.environ.get("SMANP_VERIFY_READ_ONLY") == "1":
        package = Path(smanp.__file__).resolve().parent
        probe = package / f".write-check-{uuid4().hex}"
        try:
            probe.touch(exist_ok=False)
        except PermissionError:
            print("Verified read-only installation")
        else:
            probe.unlink()
            raise AssertionError("Installed package is writable")
    print(platform.platform(), sys.version, smanp.__file__)
    for target in ("generic", "cursor", "claude", "chatgpt"):
        written = install_skill("build-smanp-plugin", target=target, directory=work / target)
        assert len(written) >= 2
    examples = _plugin_examples()["examples"]
    assert set(examples) == {"roc", "simos", "macbeth", "ai_markdown", "leave_one_out"}
    for name in examples:
        _plugin_examples(name, work / name)
        package = build_plugin(work / name)
        artifact = inspect_artifact(package)
        if name == "roc":
            digest = artifact.digest
            PluginStore().install(package, digest=digest)
    api = DecisionAPI()
    goal = api.add_node(api.add_cluster("Goal").id, "Choice")
    nodes = [api.add_alternative(label) for label in ("A", "B")]
    for node in nodes:
        api.connect(goal.id, node.id)
    net = api.decision.root
    key = net.comparison_key_node_cluster(goal.id, net.alternatives_cluster().id)
    vp = api.decision.view_points[0].id
    api.set_comparison_method(key, "examples.roc:roc")
    api.set_judgment(key, vp, [node.id for node in nodes])
    item = api.add_analysis("structure_summary")
    path = api.save(work / "trial.smanp")
    with ZipFile(path) as archive:
        assert sum(name.endswith(".smanpplugin") for name in archive.namelist()) == 1
    profile(work / "reader")
    reader = DecisionAPI()
    try:
        reader.open(path)
    except GateError as exc:
        assert exc.payload["code"] == "plugin_untrusted"
    else:
        raise AssertionError("New profile bypassed review")
    trust_digest(path, digest)
    reader.open(path)
    assert math.isclose(reader.local_priority(key, vp)[nodes[0].id], .75)
    assert reader.run_analysis(item.id)
    print("Installed plugin round trip passed")


if __name__ == "__main__":
    with TemporaryDirectory() as directory:
        verify(Path(directory).resolve())
