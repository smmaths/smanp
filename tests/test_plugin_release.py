"""Release boundaries that require multiple calls, profiles or UI surfaces."""

import shutil

import pytest

from smanp.library import DecisionAPI
from smanp.plugins.build import build_plugin
from smanp.plugins.upgrade import apply_upgrade, preview_upgrade
from smanp.storage.inspection import inspect_artifact, inspect_package
from test_plugin_examples import ROOT, _hierarchy, _install, _seed_official


@pytest.fixture(autouse=True)
def profile(tmp_path, monkeypatch):
    monkeypatch.setattr(
        "smanp.storage.approvals.approval_path", lambda: tmp_path / "approval.db"
    )
    monkeypatch.setenv("SMANP_IPC_DIR", str(tmp_path / "ipc"))


@pytest.fixture
def awesome(tmp_path, monkeypatch):
    official = tmp_path / "official"
    official.mkdir()
    _seed_official(official)
    monkeypatch.setattr("smanp.plugins.store.official_root", lambda: official)
    root = ROOT / "tests/fixtures/awesome"
    _install(root / "v14", tmp_path, None)
    api = DecisionAPI()
    key, ids = _hierarchy(api, ("A", "B"))
    api.set_comparison_method(key, "examples.awesome:score")
    api.set_judgment(key, api.decision.view_points[0].id, ids)
    api.add_analysis("structure_summary", "Structure")
    path = api.save(tmp_path / "source")
    project = tmp_path / "project"
    shutil.copytree(root / "v20", project)
    target = build_plugin(project, official / "awesome.smanpplugin")
    return path, project, target


def prepare(path, target):
    digest = inspect_artifact(target).digest
    preview = preview_upgrade(path, "examples.awesome", "2.0.0", digest=digest)
    return dict(
        package="examples.awesome",
        version="2.0.0",
        digest=digest,
        expected_revision=preview["revision"],
    )


def test_concurrent_edit_and_interrupted_save(awesome, monkeypatch):
    path, project, target = awesome
    original = path.read_bytes()
    params = prepare(path, target)
    assert path.read_bytes() == original
    writer = DecisionAPI()
    writer.open(path)
    writer.decision.name = "Concurrent edit"
    writer.save()
    edited = path.read_bytes()
    with pytest.raises(ValueError, match="changed"):
        apply_upgrade(path, **params)
    assert path.read_bytes() == edited != original
    params = prepare(path, target)

    def interrupt(src, dest):
        if dest == path:
            raise OSError("simulated interruption")
        return replace(src, dest)

    import os

    replace = os.replace
    monkeypatch.setattr(os, "replace", interrupt)
    with pytest.raises(OSError, match="simulated interruption"):
        apply_upgrade(path, **params)
    assert path.read_bytes() == edited
    assert not list(path.parent.glob("*.tmp"))
    assert inspect_package(path).model["name"] == "Concurrent edit"


def test_failed_conversion_preserves_source(awesome):
    path, project, target = awesome
    original = path.read_bytes()
    module = project / "src/awesome/method.py"
    module.write_text(
        module.read_text().replace(
            "return list(payload)", 'raise ValueError("conversion failed")'
        )
    )
    build_plugin(project, target)
    with pytest.raises(ValueError, match="conversion failed"):
        prepare(path, target)
    assert path.read_bytes() == original


def test_unchanged_schema_preview_history_and_independent_copy(awesome, tmp_path):
    path, project, target = awesome
    original = path.read_bytes()
    meta = project / "pyproject.toml"
    meta.write_text(
        meta.read_text().replace('"prioritizer:score" = 2', '"prioritizer:score" = 1')
    )
    module = project / "src/awesome/method.py"
    module.write_text(
        module.read_text()
        .replace("data_version = 2", "data_version = 1")
        .replace("return list(payload)", 'raise ValueError("should never migrate")')
    )
    build_plugin(project, target)
    params = prepare(path, target)
    upgraded = apply_upgrade(path, out=tmp_path / "copy", **params)
    assert upgraded["before"]["scores"] != upgraded["after"]["scores"]
    other = DecisionAPI()
    other.open(upgraded["saved"])
    assert other.decision.plugin_history[-1]["revision"] == params["expected_revision"]
    assert other.catalog.analysis("structure_summary").plugin
    assert other.synthesize()["scores"] == pytest.approx(upgraded["after"]["scores"])
    assert path.read_bytes() == original
    with pytest.raises(FileExistsError):
        apply_upgrade(path, out=tmp_path / "copy", **params)


def test_shared_settings_roundtrip_and_survey(tmp_path):
    from smanp.plugin import Invalid
    from smanp.survey.spec import structure_fingerprint

    api = DecisionAPI()
    api.new("Settings")
    key, (a, b) = _hierarchy(api, ("A", "B"))
    api.set_comparison_method(key, "simplified")
    vp = api.decision.view_points[0].id
    api.set_judgment(key, vp, {f"{a}|{b}": 1})
    before = structure_fingerprint(api)
    api.set_comparison_settings(key, {"prefer": 5})
    assert structure_fingerprint(api) != before
    with pytest.raises(Invalid):
        api.set_comparison_settings(key, {"unknown": 4})
    path = tmp_path / "settings.smanp"
    api.save(path)
    reopened = DecisionAPI()
    reopened.open(path)
    assert reopened.local_priority(key, vp)[a] == pytest.approx(5 / 6)
    assert structure_fingerprint(reopened) == structure_fingerprint(api)


def test_installed_trial_plugins_together(tmp_path):
    root = ROOT / "tests/fixtures/installed_trial"
    for project in ("squared", "spread"):
        _install(root / project, tmp_path, None)
    api = DecisionAPI()
    key, (a, b) = _hierarchy(api, ("A", "B"))
    vp = api.decision.view_points[0].id
    api.set_comparison_method(key, "local.squared:score")
    api.set_judgment(key, vp, {a: 1, b: 2})
    item = api.add_analysis(
        "local.spread:summary", options={"target": {"key": key, "view_point_id": vp}}
    )
    path = api.save(tmp_path / "trial.smanp")
    second = DecisionAPI()
    second.open(path)
    assert second.local_priority(key, vp) == pytest.approx({a: 0.2, b: 0.8})
    assert second.run_analysis(item.id)["spread"] == pytest.approx(0.6)


def test_installed_example_copy_is_editable(tmp_path, monkeypatch):
    import stat
    from smanp.cli import main as cli

    source = tmp_path / "distribution" / "inverse_cost"
    shutil.copytree(ROOT / "smanp/resources/examples/inverse_cost", source)
    monkeypatch.setattr(cli, "_example_root", lambda: source.parent)
    readme = source / "README.md"
    original = readme.stat().st_mode
    try:
        readme.chmod(stat.S_IREAD)
        dest = tmp_path / "editable"
        cli._plugin_examples("inverse_cost", dest)
        assert (dest / "README.md").stat().st_mode & stat.S_IWRITE
        assert not list(dest.rglob("__pycache__"))
        with pytest.raises(ValueError):
            cli._plugin_examples("..", tmp_path / "escape")
    finally:
        readme.chmod(original)
