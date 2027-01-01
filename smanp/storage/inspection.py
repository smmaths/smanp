"""Static inspection only. This module never resolves a Python entry point."""

from __future__ import annotations

import hashlib
import keyword
import re
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Mapping

from .archive import Budget, InspectionError, metadata, read_archive

Catalog = Mapping[tuple[str, str], str]  # (package ID, release) -> trusted digest
_PACKAGE = r"[a-z][a-z0-9_-]*(?:\.[a-z][a-z0-9_-]*)+"
_RELEASE = r"[0-9]+(?:\.[0-9]+){1,2}(?:[-+][0-9A-Za-z.+-]+)?"
_CAPABILITY = r"(?:prioritizer|analysis):[a-z][a-z0-9_-]*"


def code_digest(role: str, text: str) -> str:
    """Bind approval to the exact source and the use made of it."""
    if role not in ("helper", "network interpreter", "node interpreter", "combiner"):
        raise InspectionError("Invalid source role")
    return "sha256:" + hashlib.sha256((role + "\0" + text).encode()).hexdigest()


@dataclass(frozen=True)
class CodeBlock:
    role: str
    location: tuple[str, ...]
    text: str
    digest: str


@dataclass(frozen=True)
class Artifact:
    manifest: dict
    digest: str
    files: dict[str, bytes]
    uses: tuple[tuple[str, ...], ...] = ()

    @property
    def sources(self):
        return tuple(name for name in self.files if name.lower().endswith(".py"))

    @property
    def browser_modules(self):
        return tuple(
            name for name in self.files if name.lower().endswith((".js", ".mjs"))
        )


@dataclass(frozen=True)
class Requirement:
    lock: dict
    uses: tuple[tuple[str, ...], ...]
    status: str
    artifact: Artifact | None


@dataclass(frozen=True)
class Inspection:
    model: dict
    files: dict[str, bytes]
    code: tuple[CodeBlock, ...]
    plugins: tuple[Requirement, ...]


def _object(value, label):
    if not isinstance(value, dict):
        raise InspectionError(f"Expected object for {label}")
    return value


def _records(data, key):
    items = data.get(key, [])
    if not isinstance(items, list):
        raise InspectionError(f"Expected array for {key}")
    for item in items:
        yield _object(item, key)


def _text(value, label, pattern=None):
    if (
        not isinstance(value, str)
        or not value.strip()
        or (pattern and not re.fullmatch(pattern, value))
    ):
        raise InspectionError(f"Invalid {label}")
    try:
        value.encode("utf-8")
    except UnicodeError as exc:
        raise InspectionError(f"Invalid UTF-8 in {label}") from exc
    return value


def _identity(record):
    package = _text(record.get("id"), "plugin ID", _PACKAGE)
    version = _text(record.get("version"), "plugin version", _RELEASE)
    if "name" in record:
        _text(record["name"], "plugin name")
    _text(record.get("api"), "plugin API", r"[0-9]+\.[0-9]+")
    versions = _object(record.get("data_versions"), "data_versions")
    if not versions:
        raise InspectionError("Missing capability data versions")
    for capability, number in versions.items():
        _text(capability, "capability", _CAPABILITY)
        if type(number) is not int or number < 1:
            raise InspectionError("Invalid data version")
    return package, version


def artifact_digest(files: Mapping[str, bytes]) -> str:
    """Version 1 hashes the exact uncompressed files, independent of ZIP order."""
    digest = hashlib.sha256(b"smanp-artifact-v1\0")
    for name in sorted(files):
        for part in (name.encode("utf-8"), files[name]):
            digest.update(len(part).to_bytes(8, "big"))
            digest.update(part)
    return "sha256:" + digest.hexdigest()


def _artifact(files):
    manifest = metadata(files, "manifest.json")
    _identity(manifest)
    if "digest" in manifest:
        raise InspectionError("Artifact digest belongs outside the manifest")
    entries = _object(manifest.get("entry_points"), "entry_points")
    if entries.keys() != manifest["data_versions"].keys():
        raise InspectionError("Entry points disagree with data versions")
    for entry in entries.values():
        module, symbol = _text(entry, "entry point", r"[\w.]+:\w+").split(":")
        path = module.replace(".", "/")
        if (
            not all(
                part.isidentifier() and not keyword.iskeyword(part)
                for part in [*module.split("."), symbol]
            )
            or len({path + ".py", path + "/__init__.py"} & files.keys()) != 1
        ):
            raise InspectionError(f"Invalid entry point: {entry}")
    for name, data in files.items():
        if name.lower().endswith(
            (".so", ".dll", ".pyd", ".dylib", ".pyc", ".exe", ".wasm", ".pyo")
        ) or data.startswith((b"\x7fELF", b"\x00asm", b"MZ\x90\x00")):
            raise InspectionError(f"Unsupported binary: {name}")
        if name.lower().endswith((".py", ".js", ".mjs")):
            if b"\0" in data:
                raise InspectionError(f"Invalid source: {name}")
            try:
                data.decode("utf-8")
            except UnicodeError as exc:
                raise InspectionError(f"Invalid source: {name}") from exc
    return Artifact(manifest, artifact_digest(files), files)


def inspect_artifact(path: str | Path) -> Artifact:
    return _artifact(read_archive(Path(path), Budget()))


def _inventory(model, *, aliases=False):
    code = []
    uses = {}

    def block(record, key, role, *location):
        source = record.get(key, "")
        if not isinstance(source, str):
            raise InspectionError(f"Invalid {role}")
        if source.strip():
            _text(source, role)
            code.append(CodeBlock(role, location, source, code_digest(role, source)))

    def reference(value, kind, *location):
        value = _text(value, kind)
        if ":" not in value and aliases:
            from smanp.catalog import LEGACY_ANALYSES, LEGACY_PRIORITIZERS

            mapping = LEGACY_PRIORITIZERS if kind == "prioritizer" else LEGACY_ANALYSES
            value = mapping.get(value, value)
        if ":" in value:
            package, local = value.split(":", 1)
            capability = _text(f"{kind}:{local}", "capability", _CAPABILITY)
            uses.setdefault(package, []).append((capability, *location))

    block(model, "helper_code", "helper")
    networks = _object(model.get("networks"), "networks")
    root_id = model.get("root_id", next(iter(networks), None))
    if not isinstance(root_id, str) or root_id not in networks:
        raise InspectionError("Invalid root network")
    for nid, net in networks.items():
        if _object(net, "network").get("id") != _text(nid, "network ID"):
            raise InspectionError("Network ID mismatch")
        block(net, "interpreter", "network interpreter", nid)
        node_ids = set()
        for cluster in _records(net, "clusters"):
            for node in _records(cluster, "nodes"):
                node_id = _text(node.get("id"), "node ID")
                if node_id in node_ids:
                    raise InspectionError("Duplicate node ID in network")
                node_ids.add(node_id)
                block(node, "interpreter", "node interpreter", nid, node_id)
                block(node, "combiner_expr", "combiner", nid, node_id)
        for key, method in _object(
            net.get("comparison_methods", {}), "methods"
        ).items():
            reference(method, "prioritizer", nid, key)
    analysis_ids = set()
    for analysis in _records(model, "analyses"):
        analysis_id = _text(analysis.get("id"), "analysis ID")
        if analysis_id in analysis_ids:
            raise InspectionError("Duplicate analysis ID")
        analysis_ids.add(analysis_id)
        reference(
            analysis.get("type_id"),
            "analysis",
            analysis_id,
        )
    return tuple(code), uses


def _attach_source(artifact, lock, uses, sources):
    if artifact is not None or not sources:
        return artifact, None
    key = lock["id"], lock["version"]
    source = sources.get(key)
    if source is None:
        return None, None
    try:
        candidate = _artifact(read_archive(Path(source), Budget()))
    except (OSError, InspectionError):
        return None, None
    if (candidate.manifest["id"], candidate.manifest["version"]) != key:
        return None, "conflict"
    if candidate.digest != lock["digest"]:
        return None, "conflict"
    for field in ("api", "data_versions"):
        if lock[field] != candidate.manifest[field]:
            return None, "conflict"
    return replace(candidate, uses=tuple(uses)), None


def _requirement(lock, uses, files, budget, catalog, installed, sources=None):
    key = _identity(lock)
    digest = _text(lock.get("digest"), "digest", r"sha256:[0-9a-f]{64}")
    source = lock.get("source", "independent")
    if source not in ("official", "independent"):
        raise InspectionError("Invalid plugin source")
    if "min_smanp" in lock:
        _text(lock["min_smanp"], "minimum SMAnp version", _RELEASE)
    if any(use[0] not in lock["data_versions"] for use in uses):
        raise InspectionError("Undeclared plugin capability")
    artifact = None
    if "embedded" in lock:
        member = _text(lock["embedded"], "embedded path", r"plugins/[^/]+\.smanpplugin")
        if source == "official":
            raise InspectionError("Official code cannot be embedded")
        if member not in files:
            raise InspectionError(f"Missing embedded artifact: {member}")
        artifact = _artifact(read_archive(files[member], budget))
        if artifact.digest != digest:
            raise InspectionError("Artifact digest mismatch")
        for field in ("id", "version", "api", "data_versions"):
            if lock[field] != artifact.manifest[field]:
                raise InspectionError(f"Manifest and lock disagree on {field}")
        artifact = replace(artifact, uses=tuple(uses))
        status = "embedded"
    else:
        official = source == "official"
        found = (catalog if official else installed).get(key)
        if found is None:
            status = "missing_official" if official else "missing_independent"
        elif found != digest:
            status = "conflict"
        else:
            status = "official" if official else "installed"
            artifact, conflict = _attach_source(artifact, lock, uses, sources)
            if conflict:
                status = conflict
    return Requirement(lock, tuple(uses), status, artifact)


def inspect_package(
    path: str | Path,
    *,
    catalog: Catalog | None = None,
    installed: Catalog | None = None,
    sources: Mapping[tuple[str, str], str | Path] | None = None,
) -> Inspection:
    """Inventory a model without constructing it, migrating it or granting approval."""
    budget = Budget()
    files = read_archive(Path(path), budget)
    model = metadata(files, "model.json")
    version = model.get("version")
    if type(version) is not int or version < 1:
        raise InspectionError("Invalid package version")
    code, uses = _inventory(model, aliases=version >= 4 or "plugins" in model)
    plugins = {}
    embedded = set()
    for lock in _records(model, "plugins"):
        package = _text(lock.get("id"), "plugin ID", _PACKAGE)
        if package in plugins:
            raise InspectionError(f"Duplicate plugin lock: {package}")
        plugins[package] = _requirement(
            lock,
            uses.pop(package, []),
            files,
            budget,
            catalog or {},
            installed or {},
            sources or {},
        )
        if "embedded" in lock:
            embedded.add(lock["embedded"])
    if uses:
        raise InspectionError(f"Missing plugin lock: {next(iter(uses))}")
    for name in files:
        if (
            name.casefold().startswith("plugins/")
            and name not in embedded
            and name != "plugins/saved-priorities.json"
        ):
            raise InspectionError(f"Unlisted plugin member: {name}")
    for document in _records(model, "documents"):
        doc_id = _text(document.get("id"), "document ID")
        member = f"documents/{doc_id}.md"
        if member not in files:
            raise InspectionError(f"Listed document missing from package: {doc_id}")
    for attachment in _records(model, "attachments"):
        att_id = _text(attachment.get("id"), "attachment ID")
        filename = _text(attachment.get("original_filename"), "attachment filename")
        if f"attachments/{att_id}/{filename}" not in files:
            raise InspectionError(f"Listed attachment missing from package: {att_id}")
    return Inspection(model, files, code, tuple(plugins.values()))
