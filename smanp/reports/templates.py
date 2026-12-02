from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path

from smanp.resources import RESOURCES_DIR

SYSTEM_TEMPLATES_DIR = RESOURCES_DIR / "report_templates"
_USER_DIR_ENV = "SMANP_REPORT_TEMPLATES_DIR"


@dataclass(frozen=True)
class ReportTemplate:
    id: str
    name: str
    body: str
    kind: str  # system | user


def user_templates_dir(explicit: Path | str | None = None) -> Path:
    if explicit is not None:
        return Path(explicit)
    import os

    env = os.environ.get(_USER_DIR_ENV)
    if env:
        return Path(env)
    try:
        from PySide6.QtCore import QStandardPaths

        base = QStandardPaths.writableLocation(
            QStandardPaths.StandardLocation.AppConfigLocation
        )
        if base:
            return Path(base) / "report_templates"
    except Exception:  # noqa: BLE001 — headless / no Qt
        pass
    return Path.home() / ".config" / "smanp" / "report_templates"


def _parse_system_file(path: Path) -> ReportTemplate | None:
    text = path.read_text(encoding="utf-8")
    name = path.stem.replace("_", " ")
    body = text
    if text.startswith("---\n"):
        end = text.find("\n---\n", 4)
        if end != -1:
            front = text[4:end]
            body = text[end + 5 :]
            for line in front.splitlines():
                if line.startswith("name:"):
                    name = line.split(":", 1)[1].strip().strip('"').strip("'")
    return ReportTemplate(
        id=f"system:{path.stem}",
        name=name,
        body=body.lstrip("\n"),
        kind="system",
    )


def _load_system_templates() -> list[ReportTemplate]:
    if not SYSTEM_TEMPLATES_DIR.is_dir():
        return []
    manifest = SYSTEM_TEMPLATES_DIR / "manifest.json"
    order: list[str] = []
    if manifest.is_file():
        try:
            order = list(json.loads(manifest.read_text(encoding="utf-8")).get("order", []))
        except json.JSONDecodeError:
            order = []
    by_stem: dict[str, ReportTemplate] = {}
    for path in sorted(SYSTEM_TEMPLATES_DIR.glob("*.md")):
        tpl = _parse_system_file(path)
        if tpl:
            by_stem[path.stem] = tpl
    out: list[ReportTemplate] = []
    seen: set[str] = set()
    for stem in order:
        if stem in by_stem:
            out.append(by_stem[stem])
            seen.add(stem)
    for stem, tpl in by_stem.items():
        if stem not in seen:
            out.append(tpl)
    return out


def _load_user_templates(directory: Path) -> list[ReportTemplate]:
    if not directory.is_dir():
        return []
    out: list[ReportTemplate] = []
    for path in sorted(directory.glob("*.md")):
        text = path.read_text(encoding="utf-8")
        name = path.stem.replace("_", " ")
        body = text
        if text.startswith("---\n"):
            end = text.find("\n---\n", 4)
            if end != -1:
                front = text[4:end]
                body = text[end + 5 :]
                for line in front.splitlines():
                    if line.startswith("name:"):
                        name = line.split(":", 1)[1].strip().strip('"').strip("'")
        out.append(
            ReportTemplate(
                id=f"user:{path.stem}",
                name=name,
                body=body.lstrip("\n"),
                kind="user",
            )
        )
    return out


def list_templates(*, user_dir: Path | str | None = None) -> list[ReportTemplate]:
    return _load_system_templates() + _load_user_templates(user_templates_dir(user_dir))


def template_by_id(
    template_id: str, *, user_dir: Path | str | None = None
) -> ReportTemplate | None:
    for tpl in list_templates(user_dir=user_dir):
        if tpl.id == template_id:
            return tpl
    return None


def search_templates(
    query: str, *, user_dir: Path | str | None = None
) -> list[ReportTemplate]:
    q = query.strip().lower()
    items = list_templates(user_dir=user_dir)
    if not q:
        return items
    return [
        t
        for t in items
        if q in t.name.lower() or q in t.body.lower()
    ]


def _slug(name: str) -> str:
    slug = re.sub(r"[^a-zA-Z0-9]+", "_", name.strip()).strip("_").lower()
    return slug or "template"


def save_user_template(
    name: str,
    body: str,
    *,
    user_dir: Path | str | None = None,
    stem: str | None = None,
) -> ReportTemplate:
    directory = user_templates_dir(user_dir)
    directory.mkdir(parents=True, exist_ok=True)
    file_stem = stem or _slug(name)
    path = directory / f"{file_stem}.md"
    path.write_text(
        f"---\nname: {name}\n---\n\n{body.lstrip()}",
        encoding="utf-8",
    )
    return ReportTemplate(id=f"user:{file_stem}", name=name, body=body.lstrip(), kind="user")


def delete_user_template(
    template_id: str, *, user_dir: Path | str | None = None
) -> None:
    if not template_id.startswith("user:"):
        raise ValueError("Only user templates can be deleted")
    stem = template_id.split(":", 1)[1]
    path = user_templates_dir(user_dir) / f"{stem}.md"
    if path.is_file():
        path.unlink()
