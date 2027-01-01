"""Load verified plugin bytes under a digest-private import namespace."""

from __future__ import annotations

import importlib
import sys
import tempfile
import threading
from pathlib import Path
from types import ModuleType

from smanp.catalog import Catalog, Release
from smanp.plugin import Analysis, Prioritizer
from smanp.storage.approvals import ApprovalStore
from smanp.storage.archive import InspectionError
from smanp.storage.inspection import Artifact, artifact_digest, inspect_artifact

_LOCK = threading.Lock()
_LOADED: dict[str, Path] = {}
_ROOT = Path(tempfile.mkdtemp(prefix="smanp-plugins-"))


class LoadError(RuntimeError):
    """A verified artifact could not be imported or bound."""


def namespace_for(digest: str) -> str:
    if not digest.startswith("sha256:") or len(digest) != 71:
        raise LoadError("Expected a full artifact digest")
    return "_smanp_" + digest.removeprefix("sha256:")


def load_artifact(artifact: Artifact) -> str:
    """Import one inspected artifact. Return its private namespace."""
    digest = artifact_digest(artifact.files)
    if digest != artifact.digest:
        raise LoadError("Artifact bytes changed after inspection")
    namespace = namespace_for(digest)
    with _LOCK:
        if namespace in sys.modules and namespace in _LOADED:
            return namespace
        root = _extract(digest, artifact.files)
        _install(namespace, root)
        try:
            importlib.import_module(namespace)
        except Exception as exc:
            unload(namespace)
            raise LoadError(f"Failed to import plugin: {exc}") from exc
        _LOADED[namespace] = root
        return namespace


def unload(namespace: str) -> None:
    """Drop a failed import. Do not call this while editors still use the release."""
    prefix = namespace + "."
    for name in [
        key for key in sys.modules if key == namespace or key.startswith(prefix)
    ]:
        del sys.modules[name]
    _LOADED.pop(namespace, None)


def resolve_release(artifact: Artifact) -> tuple[dict, dict]:
    """Import entry points and return prioritizer and analysis classes."""
    namespace = namespace_for(artifact.digest)
    fresh = namespace not in _LOADED
    load_artifact(artifact)
    prioritizers = {}
    analyses = {}
    try:
        for capability, entry in artifact.manifest["entry_points"].items():
            kind, local = capability.split(":", 1)
            module_name, symbol = entry.split(":")
            module = importlib.import_module(f"{namespace}.{module_name}")
            cls = getattr(module, symbol)
            if kind == "prioritizer":
                if not isinstance(cls, type) or not issubclass(cls, Prioritizer):
                    raise LoadError(f"{capability} is not a Prioritizer")
                prioritizers[local] = cls
            elif kind == "analysis":
                if not isinstance(cls, type) or not issubclass(cls, Analysis):
                    raise LoadError(f"{capability} is not an Analysis")
                analyses[local] = cls
            else:
                raise LoadError(f"Unknown capability {capability}")
    except Exception:
        if fresh:
            unload(namespace)
        raise
    return prioritizers, analyses


def bind_artifact(catalog: Catalog, artifact: Artifact) -> None:
    release = Release(
        artifact.manifest["id"], artifact.manifest["version"], artifact.digest
    )
    prioritizers, analyses = resolve_release(artifact)
    catalog.bind(release, prioritizers=prioritizers, analyses=analyses)
    catalog.remember_files(release.package, artifact.files)


def bind_snapshot(catalog: Catalog, snapshot, store: ApprovalStore, path) -> None:
    """Bind approved artifacts already verified by inspection. Never substitute."""
    for requirement in snapshot.plugins:
        artifact = _available(requirement, store)
        if artifact is None:
            continue
        if artifact.digest != requirement.lock["digest"]:
            continue
        try:
            store.require(artifact, decision=path)
        except PermissionError:
            continue
        try:
            bind_artifact(catalog, artifact)
        except (LoadError, ValueError, ImportError, AttributeError, InspectionError):
            continue


def _available(requirement, store: ApprovalStore) -> Artifact | None:
    if requirement.artifact is not None:
        return requirement.artifact
    if requirement.status not in ("official", "installed"):
        return None
    key = requirement.lock["id"], requirement.lock["version"]
    source = store.distribution_sources.get(key)
    if source is None:
        return None
    try:
        candidate = inspect_artifact(source)
    except (OSError, InspectionError):
        return None
    if (
        candidate.digest == requirement.lock["digest"]
        and (candidate.manifest["id"], candidate.manifest["version"]) == key
    ):
        return candidate
    return None


def _extract(digest: str, files: dict[str, bytes]) -> Path:
    root = _ROOT / digest.removeprefix("sha256:")
    if root.exists():
        return root
    root.mkdir(mode=0o700)
    for name, data in files.items():
        target = root / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
    return root


def _install(namespace: str, root: Path) -> None:
    module = ModuleType(namespace)
    module.__path__ = [str(root)]
    module.__package__ = namespace
    module.__file__ = str(root / "manifest.json")
    sys.modules[namespace] = module
