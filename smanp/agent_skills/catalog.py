from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import Any

import yaml

from smanp.plans.paths import agent_skills_root


def _catalog() -> dict[str, Any]:
    path = agent_skills_root() / "catalog.yaml"
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or "skills" not in data:
        raise ValueError(f"Invalid skills catalog: {path}")
    return data


def list_skills(*, target: str | None = None) -> list[dict[str, Any]]:
    skills = list(_catalog().get("skills") or [])
    if target:
        skills = [s for s in skills if target in (s.get("targets") or [])]
    return skills


def get_skill(skill_id: str) -> dict[str, Any]:
    for skill in list_skills():
        if skill.get("id") == skill_id:
            return skill
    raise KeyError(f"Unknown skill: {skill_id}")


def show_skill(skill_id: str) -> dict[str, Any]:
    skill = get_skill(skill_id)
    root = agent_skills_root() / str(skill.get("path") or skill_id)
    return {
        **skill,
        "resource_path": str(root),
        "files": sorted(str(p.relative_to(root)) for p in root.rglob("*") if p.is_file()),
    }


def _copy_tree(src: Path, dest: Path, *, force: bool) -> list[Path]:
    if dest.exists():
        if not force:
            raise FileExistsError(f"Destination exists: {dest} (use --force)")
        shutil.rmtree(dest)
    written: list[Path] = []
    for path in src.rglob("*"):
        if not path.is_file():
            continue
        rel = path.relative_to(src)
        target = dest / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, target)
        written.append(target)
    return written


def install_skill(
    skill_id: str,
    *,
    target: str,
    user: bool = True,
    project: Path | None = None,
    directory: Path | None = None,
    force: bool = False,
) -> list[Path]:
    skill = get_skill(skill_id)
    targets = skill.get("targets") or []
    if target not in targets:
        raise ValueError(f"Skill {skill_id!r} does not support target {target!r}")

    pack = agent_skills_root() / str(skill.get("path") or skill_id)
    common = pack / "common.md"

    if target == "cursor":
        if directory is not None:
            dest = Path(directory) / skill_id
        elif project is not None:
            dest = Path(project) / ".cursor" / "skills" / skill_id
        elif user:
            dest = Path.home() / ".cursor" / "skills" / skill_id
        else:
            dest = Path.cwd() / ".cursor" / "skills" / skill_id
        src = pack / "cursor"
        written = _copy_tree(src, dest, force=force)
        if common.is_file():
            shutil.copy2(common, dest / "common.md")
            written.append(dest / "common.md")
        return written

    if target == "claude":
        base = Path(directory) if directory else (Path(project) if project else Path.cwd())
        dest = base / ".claude" / "skills" / skill_id
        src = pack / "claude"
        written = _copy_tree(src, dest, force=force)
        if common.is_file():
            shutil.copy2(common, dest / "common.md")
            written.append(dest / "common.md")
        return written

    if target == "chatgpt":
        base = Path(directory) if directory else Path.cwd() / "smanp-agent-skills" / "chatgpt"
        dest = base / skill_id
        src = pack / "chatgpt"
        written = _copy_tree(src, dest, force=force)
        if common.is_file():
            shutil.copy2(common, dest / "common.md")
            written.append(dest / "common.md")
        return written

    if target == "generic":
        base = Path(directory) if directory else Path.cwd() / "smanp-agent-skills" / "generic"
        dest = base / skill_id
        src = pack / "generic"
        written = _copy_tree(src, dest, force=force)
        if common.is_file():
            shutil.copy2(common, dest / "common.md")
            written.append(dest / "common.md")
        return written

    raise ValueError(f"Unsupported target: {target}")


def uninstall_skill(
    skill_id: str,
    *,
    target: str,
    user: bool = True,
    project: Path | None = None,
    directory: Path | None = None,
) -> Path:
    if target == "cursor":
        if directory is not None:
            dest = Path(directory) / skill_id
        elif project is not None:
            dest = Path(project) / ".cursor" / "skills" / skill_id
        elif user:
            dest = Path.home() / ".cursor" / "skills" / skill_id
        else:
            dest = Path.cwd() / ".cursor" / "skills" / skill_id
    elif target == "claude":
        base = Path(directory) if directory else (Path(project) if project else Path.cwd())
        dest = base / ".claude" / "skills" / skill_id
    elif target == "chatgpt":
        base = Path(directory) if directory else Path.cwd() / "smanp-agent-skills" / "chatgpt"
        dest = base / skill_id
    elif target == "generic":
        base = Path(directory) if directory else Path.cwd() / "smanp-agent-skills" / "generic"
        dest = base / skill_id
    else:
        raise ValueError(f"Unsupported target: {target}")
    if not dest.exists():
        raise FileNotFoundError(dest)
    shutil.rmtree(dest)
    return dest


def skills_as_json(skills: list[dict[str, Any]]) -> str:
    return json.dumps(skills, indent=2)
