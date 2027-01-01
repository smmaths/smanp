"""Installed plugin releases, official copies and development snapshots."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

from smanp.plugins.build import BuildError, build_plugin
from smanp.storage import approvals
from smanp.storage.approvals import ApprovalStore
from smanp.storage.archive import InspectionError
from smanp.storage.inspection import inspect_artifact, inspect_package

INDEX = "index.json"


class StoreError(ValueError):
    """The plugin store rejected an install, export or development action."""


def plugin_root() -> Path:
    return approvals.approval_path().parent / "plugins"


def official_root() -> Path:
    from smanp.plugins.official import ensure_official_archives

    return ensure_official_archives()


class PluginStore:
    """Machine-local releases. Snapshots stay immutable until an explicit reload."""

    def __init__(self, root: Path | None = None, *, official: Path | None = None):
        self.root = Path(root) if root is not None else plugin_root()
        self.official_root = Path(official) if official is not None else official_root()
        self.index_path = self.root / INDEX

    def _index(self) -> dict:
        if not self.index_path.exists():
            return {"releases": []}
        return json.loads(self.index_path.read_text(encoding="utf-8"))

    def _write(self, index: dict) -> None:
        self.root.mkdir(mode=0o700, parents=True, exist_ok=True)
        tmp = self.index_path.with_suffix(".tmp")
        tmp.write_text(json.dumps(index, indent=2) + "\n", encoding="utf-8")
        tmp.replace(self.index_path)

    def records(self) -> list[dict]:
        official = []
        if self.official_root.is_dir():
            for path in sorted(self.official_root.glob("*.smanpplugin")):
                artifact = inspect_artifact(path)
                official.append(
                    {
                        "id": artifact.manifest["id"],
                        "version": artifact.manifest["version"],
                        "digest": artifact.digest,
                        "source": "official",
                        "enabled": True,
                        "redistributable": True,
                        "development": False,
                        "link": None,
                        "path": str(path),
                    }
                )
        installed = list(self._index()["releases"])
        if any(row.get("source") not in ("installed", "link") for row in installed):
            raise StoreError("Invalid installed release source")
        return official + installed

    def official_catalog(self) -> dict[tuple[str, str], str]:
        return {
            (row["id"], row["version"]): row["digest"]
            for row in self.records()
            if row["source"] == "official"
        }

    def installed_catalog(self) -> dict[tuple[str, str], str]:
        return {
            (row["id"], row["version"]): row["digest"]
            for row in self.records()
            if row["source"] != "official" and row.get("enabled", True)
        }

    def sources(self) -> dict[tuple[str, str], Path]:
        found = {}
        for row in self.records():
            if row["source"] != "official" and not row.get("enabled", True):
                continue
            found[(row["id"], row["version"])] = Path(row["path"])
        return found

    def inspect(self, target: str | Path) -> dict:
        """Return metadata for an archive, project or installed identity. Runs nothing."""
        path = Path(target)
        if path.is_file():
            return _artifact_info(inspect_artifact(path), path=str(path))
        if path.is_dir():
            archive = self._snapshot(path)
            info = _artifact_info(inspect_artifact(archive), path=str(path.resolve()))
            info["development"] = True
            return info
        plugin_id, version = _split_id(str(target))
        return dict(self._require(plugin_id, version))

    def install(
        self,
        archive: str | Path,
        *,
        digest: str,
        approvals: ApprovalStore | None = None,
        development: bool = False,
        link: str | None = None,
        replace: bool = False,
    ) -> dict:
        artifact = inspect_artifact(archive)
        if artifact.digest != digest:
            raise StoreError("Install digest does not match the inspected archive")
        key = artifact.manifest["id"], artifact.manifest["version"]
        existing = self._find(*key)
        if existing and existing["source"] == "official":
            raise StoreError("Official releases are managed by SMAnp updates")
        if existing and existing["digest"] != digest and not replace:
            raise StoreError(f"Conflicting digest for {key[0]} {key[1]}")
        dest = (
            self.root
            / "releases"
            / key[0]
            / key[1]
            / f"{digest.removeprefix('sha256:')}.smanpplugin"
        )
        dest.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        shutil.copyfile(archive, dest)
        record = {
            "id": key[0],
            "version": key[1],
            "digest": digest,
            "source": "link" if development else "installed",
            "enabled": True,
            "redistributable": _redistributable(artifact),
            "development": development,
            "link": link,
            "path": str(dest),
        }
        self._replace(record)
        store = approvals or ApprovalStore()
        store.approve_installed(artifact, digest=digest)
        return record

    def export(self, plugin_id: str, dest: str | Path, *, version: str | None = None) -> Path:
        row = self._require(plugin_id, version)
        if not row.get("redistributable", True):
            raise StoreError("This release cannot be redistributed")
        target = Path(dest)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(row["path"], target)
        return target

    def disable(self, plugin_id: str, *, version: str | None = None) -> dict:
        return self._set_enabled(plugin_id, version, False)

    def enable(self, plugin_id: str, *, version: str | None = None) -> dict:
        return self._set_enabled(plugin_id, version, True)

    def remove(self, plugin_id: str, *, version: str | None = None) -> None:
        row = self._require(plugin_id, version)
        if row["source"] == "official":
            raise StoreError("Official releases are managed by SMAnp updates")
        path = Path(row["path"])
        if path.exists():
            path.unlink()
        index = self._index()
        index["releases"] = [
            item
            for item in index["releases"]
            if (item["id"], item["version"]) != (row["id"], row["version"])
        ]
        self._write(index)

    def link(self, project: str | Path, *, digest: str, approvals=None) -> dict:
        archive = self._snapshot(project)
        return self.install(
            archive,
            digest=digest,
            approvals=approvals,
            development=True,
            link=str(Path(project).resolve()),
        )

    def reload(self, plugin_id: str, *, digest: str, approvals=None) -> dict:
        plugin, version = _split_id(plugin_id)
        row = self._require(plugin, version)
        if not row.get("development") or not row.get("link"):
            raise StoreError("Only a development link can be reloaded")
        archive = self._snapshot(row["link"])
        return self.install(
            archive,
            digest=digest,
            approvals=approvals,
            development=True,
            link=row["link"],
            replace=True,
        )

    def unlink(self, plugin_id: str) -> dict:
        plugin, version = _split_id(plugin_id)
        row = dict(self._require(plugin, version))
        if not row.get("development"):
            raise StoreError("That release is not a development link")
        row.update(development=False, source="installed", link=None)
        self._replace(row)
        return row

    def discovery(self, model: str | Path | None = None, *, approvals=None) -> dict:
        store = approvals or ApprovalStore()
        attach_host(store, self)
        installed = []
        for row in self.records():
            item = dict(row)
            try:
                artifact = inspect_artifact(row["path"])
                item["trust"] = store.status(artifact)
            except (OSError, InspectionError):
                item["trust"] = "unavailable"
            installed.append(item)
        decision = []
        if model is not None:
            snapshot = inspect_package(model, **inspect_kwargs(self, store))
            current = {(row["id"], row["version"]): row for row in self.records()}
            for requirement in snapshot.plugins:
                lock = requirement.lock
                key = lock["id"], lock["version"]
                local = current.get(key)
                decision.append(
                    {
                        "id": lock["id"],
                        "version": lock["version"],
                        "digest": lock["digest"],
                        "source": lock.get("source", "independent"),
                        "status": requirement.status,
                        "uses": [list(use) for use in requirement.uses],
                        "development": bool(local and local.get("development")),
                        "enabled": None if local is None else local.get("enabled", True),
                    }
                )
        return {"installed": installed, "decision": decision}

    def _snapshot(self, project: str | Path) -> Path:
        folder = self.root / "builds"
        folder.mkdir(mode=0o700, parents=True, exist_ok=True)
        dest = folder / "snapshot.smanpplugin"
        try:
            return build_plugin(project, dest)
        except (BuildError, InspectionError) as exc:
            raise StoreError(str(exc)) from exc

    def _find(self, plugin_id: str, version: str) -> dict | None:
        for row in self.records():
            if row["id"] == plugin_id and row["version"] == version:
                return row
        return None

    def _require(self, plugin_id: str, version: str | None) -> dict:
        matches = [
            row
            for row in self.records()
            if row["id"] == plugin_id and (version is None or row["version"] == version)
        ]
        if not matches:
            raise StoreError(f"Unknown plugin: {plugin_id}")
        if version is None and len(matches) > 1:
            raise StoreError(f"Specify a version for {plugin_id}")
        return matches[0]

    def _replace(self, record: dict) -> None:
        if record["source"] == "official":
            raise StoreError("Official releases are managed by SMAnp updates")
        index = self._index()
        index["releases"] = [
            row
            for row in index["releases"]
            if (row["id"], row["version"]) != (record["id"], record["version"])
        ]
        index["releases"].append(record)
        self._write(index)

    def _set_enabled(self, plugin_id: str, version: str | None, enabled: bool) -> dict:
        row = dict(self._require(plugin_id, version), enabled=enabled)
        if row["source"] == "official":
            raise StoreError("Official releases are managed by SMAnp updates")
        self._replace(row)
        return row


def _artifact_info(artifact, *, path: str) -> dict:
    return {
        "id": artifact.manifest["id"],
        "version": artifact.manifest["version"],
        "digest": artifact.digest,
        "api": artifact.manifest["api"],
        "entry_points": artifact.manifest["entry_points"],
        "data_versions": artifact.manifest["data_versions"],
        "files": sorted(artifact.files),
        "path": path,
        "redistributable": _redistributable(artifact),
    }


def _redistributable(artifact) -> bool:
    return bool(artifact.manifest.get("redistributable", True))


def _split_id(value: str) -> tuple[str, str | None]:
    if "@" in value:
        plugin_id, version = value.split("@", 1)
        return plugin_id, version
    return value, None


def attach_host(store: ApprovalStore, plugins: PluginStore | None = None) -> PluginStore:
    """Give the approval store the host catalog and verified source paths."""
    plugins = plugins or PluginStore()
    if not store._catalog:
        store._catalog.update(plugins.official_catalog())
    for key, path in plugins.sources().items():
        store.distribution_sources.setdefault(key, path)
    return plugins


def inspect_kwargs(
    plugins: PluginStore | None = None, store: ApprovalStore | None = None
) -> dict:
    plugins = plugins or PluginStore()
    catalog = dict(plugins.official_catalog())
    if store is not None:
        catalog.update(store.catalog)
    sources = plugins.sources()
    if store is not None:
        sources.update(store.distribution_sources)
    return {
        "catalog": catalog,
        "installed": plugins.installed_catalog(),
        "sources": sources,
    }
