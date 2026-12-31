"""B1 checks use only local synthetic archives and inert marker code."""

import io
import json
import stat
import zipfile

import pytest

from smanp.model.decision import Decision
from smanp.storage import (
    InspectionError,
    inspect_artifact,
    inspect_package,
    load_package,
)
from smanp.storage import archive
from smanp.storage.inspection import artifact_digest

MEMBER = "plugins/awesome.smanpplugin"
PLUGIN = "acme.awesome"
DIGEST = "sha256:" + "a" * 64


def zipped(files, compression=zipfile.ZIP_DEFLATED):
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, "w", compression) as z:
        for name, data in files.items():
            z.writestr(name, data)
    return stream.getvalue()


def model():
    return {
        "version": 1,
        "root_id": "root",
        "networks": {
            "root": {"id": "root", "name": "Root"},
            "unused": {"id": "unused", "name": "Inactive"},
        },
    }


def write(tmp_path, data, extra=None):
    path = tmp_path / "test.smanp"
    path.write_bytes(zipped({"model.json": json.dumps(data), **(extra or {})}))
    return path


def lock():
    return {
        "id": PLUGIN,
        "version": "1.4.0",
        "api": "1.0",
        "digest": DIGEST,
        "data_versions": {"prioritizer:score": 1},
    }


def artifact(source=b""):
    manifest = lock()
    del manifest["digest"]
    manifest["entry_points"] = {"prioritizer:score": "awesome.method:Awesome"}
    return {
        "manifest.json": json.dumps(manifest).encode(),
        "awesome/__init__.py": source,
        "awesome/method.py": source,
        "awesome/survey.js": b"// inert survey",
    }


def test_static_inventory_never_constructs_or_executes(tmp_path, monkeypatch):
    marker = tmp_path / "executed"
    source = f"open({str(marker)!r}, 'w').close()"
    data = model()
    data["helper_code"] = source
    data["networks"]["root"]["interpreter"] = source
    data["networks"]["unused"].update(
        clusters=[
            {"nodes": [{"id": "n", "interpreter": source, "combiner_expr": source}]}
        ],
        comparison_methods={"clusters:unused:n": "acme.awesome:score"},
    )
    files = artifact(source.encode())
    data["plugins"] = [dict(lock(), digest=artifact_digest(files), embedded=MEMBER)]
    path = write(tmp_path, data, {MEMBER: zipped(files)})
    monkeypatch.setattr(
        Decision, "from_dict", lambda *_: pytest.fail("model construction")
    )
    result = inspect_package(path)
    assert {block.role: block.location for block in result.code} == {
        "helper": (),
        "network interpreter": ("root",),
        "node interpreter": ("unused", "n"),
        "combiner": ("unused", "n"),
    }
    assert len({block.digest for block in result.code}) == 4
    assert all(block.text == source for block in result.code)
    (plugin,) = result.plugins
    assert plugin.status == "embedded"
    assert plugin.uses == (("prioritizer:score", "unused", "clusters:unused:n"),)
    assert plugin.artifact.sources == ("awesome/__init__.py", "awesome/method.py")
    assert plugin.artifact.browser_modules == ("awesome/survey.js",)
    with pytest.raises(ValueError, match="Plugin decisions"):
        load_package(path)
    assert not marker.exists()


def test_official_requirements_and_missing_independent(tmp_path):
    data = model()
    data["analyses"] = [{"id": "a", "type_id": "acme.stats:summary"}]
    data["networks"]["unused"]["comparison_methods"] = {"cmp": "acme.awesome:score"}
    data["plugins"] = [
        dict(lock(), source="official", min_smanp="1.2.0"),
        dict(
            lock(),
            id="acme.stats",
            source="official",
            data_versions={"analysis:summary": 1},
        ),
        dict(lock(), id="other.method"),
    ]
    path = write(tmp_path, data)
    catalog = {(PLUGIN, "1.4.0"): DIGEST, ("acme.stats", "1.4.0"): DIGEST}
    result = inspect_package(path, installed=catalog)
    assert [p.status for p in result.plugins] == [
        "missing_official",
        "missing_official",
        "missing_independent",
    ]
    assert result.plugins[0].uses == (("prioritizer:score", "unused", "cmp"),)
    assert result.plugins[1].uses == (("analysis:summary", "a"),)
    result = inspect_package(
        path, catalog=catalog, installed={("other.method", "1.4.0"): DIGEST}
    )
    assert [p.status for p in result.plugins] == ["official", "official", "installed"]
    result = inspect_package(
        path, catalog={(PLUGIN, "1.4.0"): "wrong", ("acme.stats", "2.0"): DIGEST}
    )
    assert [p.status for p in result.plugins[:2]] == ["conflict", "missing_official"]


def test_standalone_digest_covers_resources_and_ignores_zip_order(tmp_path):
    files = artifact()
    path = tmp_path / "awesome.smanpplugin"
    path.write_bytes(zipped(dict(reversed(files.items())), zipfile.ZIP_STORED))
    assert inspect_artifact(path).digest == artifact_digest(files)
    files["awesome/survey.js"] += b" changed"
    assert inspect_artifact(path).digest != artifact_digest(files)


@pytest.mark.parametrize(
    "change,error",
    [
        ({"digest": "invalid"}, "digest"),
        ({"id": "bad/id"}, "plugin ID"),
        ({"data_versions": {"analysis:x": True}}, "data version"),
        ({"source": "official", "embedded": MEMBER}, "cannot be embedded"),
        ({"embedded": MEMBER}, "Missing embedded"),
        ({"embedded": "../a"}, "embedded path"),
    ],
)
def test_invalid_lock(tmp_path, change, error):
    with pytest.raises(InspectionError, match=error):
        inspect_package(
            write(tmp_path, dict(model(), plugins=[dict(lock(), **change)]))
        )


def test_duplicate_or_incomplete_locks(tmp_path):
    data = model()
    data["networks"]["root"]["comparison_methods"] = {"k": "acme.awesome:other"}
    for locks, error in [([], "Missing plugin lock"), ([lock()], "Undeclared")]:
        with pytest.raises(InspectionError, match=error):
            inspect_package(write(tmp_path, dict(data, plugins=locks)))
    with pytest.raises(InspectionError, match="Duplicate plugin lock"):
        inspect_package(write(tmp_path, dict(model(), plugins=[lock(), lock()])))
    with pytest.raises(InspectionError, match="Unlisted"):
        inspect_package(write(tmp_path, model(), {MEMBER: zipped(artifact())}))


def test_embedded_bytes_verified_even_when_installed(tmp_path):
    files = artifact()
    record = dict(lock(), embedded=MEMBER, digest=artifact_digest(files))
    data = dict(model(), plugins=[record])
    installed = {(PLUGIN, "1.4.0"): record["digest"]}
    for payload, error in [
        (b"broken", "ZIP"),
        (zipped(artifact(b"changed")), "digest mismatch"),
    ]:
        with pytest.raises(InspectionError, match=error):
            inspect_package(
                write(tmp_path, data, {MEMBER: payload}), installed=installed
            )
    record["version"] = "1.5"
    with pytest.raises(InspectionError, match="disagree"):
        inspect_package(write(tmp_path, data, {MEMBER: zipped(files)}))


@pytest.mark.parametrize("inner", [True, False])
@pytest.mark.parametrize(
    "bad", ["../escape", "/absolute", "a\\b", "a//b", "A", "a/path"]
)
def test_ambiguous_paths_on_both_layers(tmp_path, inner, bad):
    extra = {"a": b"", bad: b""}
    if inner:
        data = dict(model(), plugins=[dict(lock(), embedded=MEMBER)])
        path = write(tmp_path, data, {MEMBER: zipped({**artifact(), **extra})})
    else:
        path = write(tmp_path, model(), extra)
    with pytest.raises(InspectionError, match="path"):
        load_package(path)


def test_links_binaries_and_missing_entry_points(tmp_path):
    path = tmp_path / "a.smanpplugin"
    link = zipfile.ZipInfo("alias")
    link.external_attr = stat.S_IFLNK << 16
    for name, error in [(link, "member"), ("lib.pyd", "binary")]:
        path.write_bytes(zipped({**artifact(), name: b"x"}))
        with pytest.raises(InspectionError, match=error):
            inspect_artifact(path)
    files = artifact()
    del files["awesome/method.py"]
    path.write_bytes(zipped(files))
    with pytest.raises(InspectionError, match="entry point"):
        inspect_artifact(path)


@pytest.mark.parametrize("bad", [b'{"id":1,"id":2}', b'{"x":NaN}', b"[]", b"\xff"])
def test_invalid_metadata_on_both_layers(tmp_path, bad):
    path = tmp_path / "a.zip"
    for entry, inspect in [
        ("manifest.json", inspect_artifact),
        ("model.json", inspect_package),
    ]:
        path.write_bytes(zipped({entry: bad}))
        with pytest.raises(InspectionError):
            inspect(path)


def test_limits_cover_nested_archives(tmp_path, monkeypatch):
    files = artifact(b" " * 5000)
    data = dict(
        model(), plugins=[dict(lock(), embedded=MEMBER, digest=artifact_digest(files))]
    )
    path = write(tmp_path, data, {MEMBER: zipped(files)})
    with pytest.raises(InspectionError, match="Too many"):
        archive.read_archive(path, archive.Budget(remaining_entries=1))
    monkeypatch.setattr(
        "smanp.storage.inspection.Budget", lambda: archive.Budget(remaining_bytes=6000)
    )
    with pytest.raises(InspectionError, match="Expanded"):
        inspect_package(path)
    monkeypatch.setattr(archive, "MAX_METADATA", 10)
    with pytest.raises(InspectionError, match="Oversized metadata"):
        inspect_package(path)
    monkeypatch.setattr(archive, "MAX_ARCHIVE", 10)
    with pytest.raises(InspectionError, match="Archive exceeds"):
        inspect_package(path)


def test_directory_limits_before_zipfile_allocates(tmp_path, monkeypatch):
    path = write(tmp_path, model())
    monkeypatch.setattr(archive, "MAX_DIRECTORY", 1)
    monkeypatch.setattr(
        zipfile, "ZipFile", lambda *_: pytest.fail("directory already allocated")
    )
    with pytest.raises(InspectionError, match="oversized ZIP directory"):
        inspect_package(path)


def test_reject_duplicate_and_non_object_metadata(tmp_path):
    path = write(tmp_path, model())
    with pytest.warns(UserWarning, match="Duplicate"):
        with zipfile.ZipFile(path, "a") as out:
            out.writestr("model.json", "{}")
    with pytest.raises(InspectionError, match="Ambiguous"):
        inspect_package(path)
    for field in [
        {"root_id": []},
        {"helper_code": {}},
        {"plugins": {}},
        {"analyses": [None]},
    ]:
        with pytest.raises(InspectionError):
            inspect_package(write(tmp_path, dict(model(), **field)))


def test_save_over_limit_preserves_existing_file(tmp_path, monkeypatch):
    from smanp.library import DecisionAPI

    path = tmp_path / "model.smanp"
    api = DecisionAPI()
    api.new("First")
    api.save(path)
    original = path.read_bytes()
    api.set_name("Second")
    monkeypatch.setattr(archive, "MAX_METADATA", 8)
    with pytest.raises(InspectionError, match="Oversized"):
        api.save(path)
    assert path.read_bytes() == original


def test_legacy_inspection_is_independent_of_migration(tmp_path, monkeypatch):
    data = model()
    data["networks"]["unused"].update(
        comparison_methods={"clusters:unused:n": "direct"},
        clusters=[{"nodes": [{"id": "n", "combiner_expr": "x + y"}]}],
    )
    monkeypatch.setattr(Decision, "from_dict", lambda *_: pytest.fail("migration"))
    result = inspect_package(write(tmp_path, data))
    assert result.plugins == ()
    assert result.code[0].location == ("unused", "n")
    assert result.code[0].text == "x + y"


def test_ambiguous_source_and_duplicate_locations(tmp_path):
    files = artifact()
    files["awesome/method/__init__.py"] = b""
    path = tmp_path / "test.smanpplugin"
    path.write_bytes(zipped(files))
    with pytest.raises(InspectionError, match="entry point"):
        inspect_artifact(path)
    data = model()
    data["networks"]["root"]["clusters"] = [{"nodes": [{"id": "x"}, {"id": "x"}]}]
    with pytest.raises(InspectionError, match="Duplicate node"):
        inspect_package(write(tmp_path, data))
