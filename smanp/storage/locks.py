"""Collect exact plugin locks for a decision and resolve bytes to persist."""

from __future__ import annotations

import platform
import sys
from pathlib import Path

import numpy
import scipy

from smanp import __version__
from smanp.plugins.store import PluginStore
from smanp.storage.archive import InspectionError
from smanp.storage.inspection import inspect_artifact

PLUGIN_VERSION = 4


def runtime_provenance() -> dict[str, str]:
    return {
        "smanp": __version__,
        "python": sys.version.split()[0],
        "platform": platform.platform(),
        "numpy": numpy.__version__,
        "scipy": scipy.__version__,
    }


def qualified_uses(decision) -> dict[str, set[str]]:
    uses: dict[str, set[str]] = {}

    def add(value: str, kind: str) -> None:
        from smanp.catalog import LEGACY_ANALYSES, LEGACY_PRIORITIZERS

        aliases = LEGACY_PRIORITIZERS if kind == "prioritizer" else LEGACY_ANALYSES
        mapped = aliases.get(value, value)
        if mapped != value:
            package = mapped.split(":", 1)[0]
            try:
                decision.catalog.release(package)
            except KeyError:
                return
        value = mapped
        if not isinstance(value, str) or ":" not in value:
            return
        package, local = value.split(":", 1)
        uses.setdefault(package, set()).add(f"{kind}:{local}")

    for net in decision.networks.values():
        seen = set()
        for item in net.list_comparisons():
            key = item["key"]
            seen.add(key)
            add(net.comparison_methods.get(key, "pairwise"), "prioritizer")
        for key, method in net.comparison_methods.items():
            if key not in seen:
                add(method, "prioritizer")
    for analysis in decision.analyses:
        add(analysis.type_id, "analysis")
    return uses


def previous_locks(decision) -> dict[str, dict]:
    snapshot = decision.package_snapshot
    if snapshot is None:
        return {
            lock["id"]: dict(lock)
            for lock in getattr(decision, "plugin_locks", []) or []
        }
    return {item.lock["id"]: dict(item.lock) for item in snapshot.plugins}


def artifact_bytes(decision, lock: dict, store: PluginStore) -> bytes | None:
    snapshot = decision.package_snapshot
    member = lock.get("embedded")
    if snapshot is not None and member and member in snapshot.files:
        return snapshot.files[member]
    key = lock["id"], lock["version"]
    source = store.sources().get(key)
    if source is None:
        return None
    try:
        artifact = inspect_artifact(source)
    except (OSError, InspectionError):
        return None
    if artifact.digest != lock["digest"]:
        return None
    return Path(source).read_bytes()


def build_locks(decision, store: PluginStore | None = None) -> tuple[list[dict], dict[str, bytes]]:
    store = store or PluginStore()
    uses = qualified_uses(decision)
    previous = previous_locks(decision)
    packages = set(uses) | set()
    # Keep a missing reference that is still named by the live model.
    packages.update(package for package in previous if package in uses)
    locks = []
    members = {}
    for package in sorted(packages):
        lock = _lock_for(decision, package, uses.get(package, set()), previous.get(package), store)
        if lock is None:
            raise ValueError(f"No exact release is locked for {package}")
        data = None
        if lock.get("source", "independent") != "official" and lock.get("redistributable", True):
            data = artifact_bytes(decision, lock, store)
            if data is not None:
                member = f"plugins/{package}-{lock['version']}.smanpplugin"
                lock["embedded"] = member
                members[member] = data
            else:
                lock.pop("embedded", None)
        else:
            lock.pop("embedded", None)
        locks.append(lock)
    return locks, members


def _lock_for(decision, package, capabilities, previous, store):
    catalog = decision.catalog
    pinned = None
    try:
        pinned = catalog.release(package)
    except KeyError:
        pinned = None
    if previous and (pinned is None or previous["digest"] == pinned.digest):
        lock = dict(previous)
    elif pinned is not None:
        lock = _fresh_lock(package, pinned.version, pinned.digest, capabilities, store)
    elif previous:
        lock = dict(previous)
    else:
        return None
    if capabilities:
        versions = dict(lock.get("data_versions") or {})
        for capability in capabilities:
            versions.setdefault(capability, 1)
        lock["data_versions"] = versions
    lock["runtime"] = runtime_provenance()
    return lock


def _fresh_lock(package, version, digest, capabilities, store):
    official = store.official_catalog().get((package, version)) == digest
    row = next(
        (
            item
            for item in store.records()
            if item["id"] == package and item["version"] == version and item["digest"] == digest
        ),
        None,
    )
    manifest = None
    if row is not None:
        try:
            manifest = inspect_artifact(row["path"]).manifest
        except (OSError, InspectionError):
            manifest = None
    lock = {
        "id": package,
        "version": version,
        "api": (manifest or {}).get("api", "1.0"),
        "digest": digest,
        "data_versions": (manifest or {}).get("data_versions")
        or {capability: 1 for capability in capabilities},
        "source": "official" if official else "independent",
        "redistributable": True if official else bool((row or {}).get("redistributable", True)),
    }
    if not official and not lock["redistributable"]:
        lock["acquisition"] = {
            "kind": "local",
            "id": package,
            "version": version,
            "digest": digest,
        }
    return lock
