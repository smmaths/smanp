"""Preview and atomically publish an explicit change of a pinned release."""

from __future__ import annotations

import hashlib
from copy import deepcopy
from pathlib import Path

from smanp.ipc.client import find_open_window
from smanp.library import DecisionAPI
from smanp.plugins.loader import bind_artifact
from smanp.plugins.store import PluginStore
from smanp.storage.inspection import inspect_artifact
from smanp.storage.locks import previous_locks
from smanp.storage.package import save_package


def revision(path):
    with Path(path).open("rb") as stream:
        return "sha256:" + hashlib.file_digest(stream, "sha256").hexdigest()


def _target(package, version, digest):
    matches = [
        row
        for row in PluginStore().records()
        if row["id"] == package
        and row["version"] == version
        and row.get("enabled", True)
        and (digest is None or row["digest"] == digest)
    ]
    if len(matches) != 1:
        raise ValueError(f"Need one enabled target release for {package} {version}")
    row = matches[0]
    artifact = inspect_artifact(row["path"])
    if (
        artifact.digest != row["digest"]
        or artifact.manifest["id"] != package
        or artifact.manifest["version"] != version
    ):
        raise ValueError("Installed target changed. Review the release again.")
    return row, artifact


def _migrate(plugin, value, start, end, hook="migrate"):
    if end < start:
        raise ValueError("Downgrades require matching data versions")
    result = deepcopy(value)
    for version in range(start, end):
        migrate = getattr(plugin, hook, None)
        if not callable(migrate):
            raise ValueError(f"Missing {hook} from data version {version}")
        result = migrate(result, version)
    return result


def _scores(api):
    result = api.synthesize()
    return {key: result[key] for key in ("scores", "ranks") if key in result}


def _prepare(path, package, version, digest, expected_revision=None):
    source = Path(path)
    original = revision(source)
    if expected_revision is not None and original != expected_revision:
        raise ValueError("Decision changed since preview. Preview again.")
    api = DecisionAPI()
    api.open(source)
    lock = previous_locks(api.decision).get(package)
    if lock is None:
        raise ValueError(f"{package} is not locked in this decision")
    row, artifact = _target(package, version, digest)
    api.approvals.require(artifact, decision=source)
    preview = dict(
        changed=lock["digest"] != artifact.digest,
        package=package,
        revision=original,
        to={"version": version, "digest": artifact.digest, "source": row["source"]},
        comparisons=[],
        analyses=[],
        unavailable=[],
    )
    preview["from"] = {"version": lock["version"], "digest": lock["digest"]}
    if not preview["changed"]:
        return api, preview

    def baseline(label, calculate):
        try:
            return calculate()
        except Exception as exc:
            preview["unavailable"].append({"location": label, "error": str(exc)})
            return None

    preview["before"] = baseline("synthesis", lambda: _scores(api))
    old = api.catalog
    replacement = old.without(package)
    bind_artifact(replacement, artifact)

    def versions(kind, local):
        key = f"{kind}:{local}"
        if key not in artifact.manifest["data_versions"]:
            raise ValueError(f"Target does not supply {key}")
        return lock["data_versions"][key], artifact.manifest["data_versions"][key]

    pending_settings = []
    pending = []
    for net in api.decision.networks.values():
        methods = {item["key"]: "pairwise" for item in net.list_comparisons()}
        methods.update(net.comparison_methods)
        for key, method in methods.items():
            qualified = old.qualified(method)
            if not qualified.startswith(package + ":"):
                continue
            bounds = versions("prioritizer", qualified.split(":", 1)[1])
            plugin = replacement.method(qualified).plugin
            if key in net.comparison_settings:
                settings = _migrate(plugin, net.comparison_settings[key], *bounds, hook="migrate_settings")
                pending_settings.append((net, key, settings))
            for vp in api.decision.view_points:
                payload = net.judgments.get(key, {}).get(vp.id)
                original_weights = baseline(
                    key, lambda: api.local_priority(key, vp.id, net.id)
                )
                migrated = (
                    None if payload is None else _migrate(plugin, payload, *bounds)
                )
                change = dict(
                    network=net.id,
                    comparison=key,
                    view_point=vp.id,
                    before=original_weights,
                    payload=migrated,
                )
                preview["comparisons"].append(change)
                pending.append((net, key, vp.id, change))
    for item in api.decision.analyses:
        qualified = old.qualified(item.type_id)
        if qualified.startswith(package + ":"):
            bounds = versions("analysis", qualified.split(":", 1)[1])
            analysis = replacement.analysis(qualified)
            item.options = analysis.validate_options(
                _migrate(analysis.plugin, item.options, *bounds)
            )
            preview["analyses"].append(item.id)

    api.decision.catalog = replacement
    for net, key, settings in pending_settings:
        from smanp.plugin._host import _configuration
        method = replacement.method(net.comparison_methods[key])
        _configuration(method.plugin.Settings, settings)
        net.comparison_settings[key] = settings
    for net, key, vp, change in pending:
        if change["payload"] is not None:
            net.judgments[key][vp] = change["payload"]
        change["after"] = api.local_priority(key, vp, net.id)
    api._touch_model()
    preview["after"] = _scores(api)
    if revision(source) != original:
        raise ValueError("Decision changed during preview. Preview again.")
    return api, preview


def preview_upgrade(path, package, version, *, digest=None):
    return _prepare(path, package, version, digest)[1]


def apply_upgrade(
    path, package, version, *, digest, expected_revision, out=None, acknowledge=False
):
    if not digest or not expected_revision:
        raise ValueError(
            "Supply the target digest and source revision from the preview"
        )
    source = Path(path)
    dest = Path(out).with_suffix(".smanp") if out else source

    def guard():
        if revision(source) != expected_revision:
            raise ValueError("Decision changed since preview. Preview again.")
        if out and (dest.exists() or dest.is_symlink()):
            raise FileExistsError("Choose a new output path")
        if not out and find_open_window(str(source)):
            raise ValueError("An open window owns this decision")

    guard()
    api, preview = _prepare(path, package, version, digest, expected_revision)
    if not preview["changed"]:
        return preview
    if preview["unavailable"] and not acknowledge:
        raise ValueError("Acknowledge unavailable baseline results before applying")
    api.decision.plugin_history.append(
        {
            "package": package,
            "from": preview["from"],
            "to": preview["to"],
            "revision": expected_revision,
        }
    )

    def verify():
        _, target = _target(package, version, digest)
        api.approvals.require(target, decision=source)
        api.require_approved()
        guard()

    save_package(api.decision, dest, before_replace=verify)
    preview["saved"] = str(dest)
    return preview
