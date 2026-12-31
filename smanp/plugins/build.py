"""Build a deterministic .smanpplugin archive from a src-layout project."""

from __future__ import annotations

import json
import os
import tempfile
import tomllib
import zipfile
from pathlib import Path

from smanp.storage.archive import InspectionError
from smanp.storage.inspection import artifact_digest, inspect_artifact

_ENTRY_GROUPS = {
    "smanp.prioritizers": "prioritizer",
    "smanp.analyses": "analysis",
}
_ROOT_FILES = ("LICENSE", "LICENSE.txt", "LICENSE.md", "README.md", "pyproject.toml")
_SKIP_NAMES = {".git", "__pycache__", ".pytest_cache", ".mypy_cache"}
_SKIP_SUFFIXES = {".pyc", ".pyo"}


class BuildError(ValueError):
    """The source project cannot be built into a plugin archive."""


def build_plugin(project: str | Path, dest: str | Path | None = None) -> Path:
    """Write a deterministic archive and return its path."""
    root = Path(project).resolve()
    files = collect_project(root)
    target = Path(dest) if dest is not None else root / f"{files_id(files)}.smanpplugin"
    target.parent.mkdir(parents=True, exist_ok=True)
    _write_zip(target, files)
    inspected = inspect_artifact(target)
    if inspected.digest != artifact_digest(files):
        raise BuildError("Built archive digest does not match the source files")
    return target


def files_id(files: dict[str, bytes]) -> str:
    manifest = json.loads(files["manifest.json"])
    return f"{manifest['id']}-{manifest['version']}"


def collect_project(root: Path) -> dict[str, bytes]:
    pyproject = root / "pyproject.toml"
    src = root / "src"
    if not pyproject.is_file():
        raise BuildError("Expected pyproject.toml")
    if not src.is_dir():
        raise BuildError("Expected a src layout")
    meta = tomllib.loads(pyproject.read_text(encoding="utf-8"))
    files = {"manifest.json": _manifest(meta)}
    for name in _ROOT_FILES:
        path = root / name
        if path.is_file():
            files[name] = path.read_bytes()
    for folder in ("docs", "cases"):
        _collect_tree(root / folder, folder, files)
    if (root / "cases.json").is_file():
        files["cases.json"] = (root / "cases.json").read_bytes()
    _collect_tree(src, "", files)
    fd, tmp_name = tempfile.mkstemp(suffix=".smanpplugin")
    os.close(fd)
    tmp_path = Path(tmp_name)
    try:
        _write_zip(tmp_path, files)
        inspect_artifact(tmp_path)
    except InspectionError as exc:
        raise BuildError(str(exc)) from exc
    finally:
        tmp_path.unlink(missing_ok=True)
    return files


def _manifest(meta: dict) -> bytes:
    project = meta.get("project") or {}
    tool = ((meta.get("tool") or {}).get("smanp") or {})
    plugin_id = tool.get("id")
    version = project.get("version")
    api = tool.get("api", "1.0")
    if not isinstance(plugin_id, str) or not isinstance(version, str):
        raise BuildError("Declare tool.smanp.id and project.version")
    entries = {}
    groups = project.get("entry-points") or {}
    for group, kind in _ENTRY_GROUPS.items():
        declared = groups.get(group) or {}
        if not isinstance(declared, dict):
            raise BuildError(f"Invalid entry point group {group}")
        for local, target in declared.items():
            entries[f"{kind}:{local}"] = target
    if not entries:
        raise BuildError("Declare at least one SMAnp entry point")
    versions = tool.get("data_versions") or {key: 1 for key in entries}
    manifest = {
        "id": plugin_id,
        "version": version,
        "api": api,
        "data_versions": versions,
        "entry_points": entries,
    }
    if "name" in tool:
        manifest["name"] = tool["name"]
    elif "name" in project:
        manifest["name"] = project["name"]
    authors = project.get("authors") or []
    if authors and isinstance(authors[0], dict) and authors[0].get("name"):
        manifest["author"] = authors[0]["name"]
    if "redistributable" in tool:
        manifest["redistributable"] = bool(tool["redistributable"])
    return (json.dumps(manifest, indent=2, sort_keys=True) + "\n").encode()


def _collect_tree(folder: Path, prefix: str, files: dict[str, bytes]) -> None:
    if not folder.exists():
        return
    if not folder.is_dir():
        raise BuildError(f"Expected a directory: {folder}")
    for path in sorted(folder.rglob("*")):
        if any(part in _SKIP_NAMES for part in path.parts):
            continue
        if path.is_symlink():
            raise BuildError(f"Symbolic links are not allowed: {path}")
        if not path.is_file() or path.suffix in _SKIP_SUFFIXES:
            continue
        relative = path.relative_to(folder).as_posix()
        name = f"{prefix}/{relative}" if prefix else relative
        if name in files:
            raise BuildError(f"Duplicate archive path: {name}")
        files[name] = path.read_bytes()


def _write_zip(path: Path, files: dict[str, bytes]) -> None:
    with zipfile.ZipFile(path, "w") as archive:
        for name in sorted(files):
            info = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            archive.writestr(info, files[name])
