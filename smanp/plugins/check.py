"""Static plugin project checks. This module never imports project code."""

from __future__ import annotations

import ast
import tomllib
from pathlib import Path

from smanp.plugins.build import BuildError, collect_project
from smanp.storage.inspection import inspect_artifact


def check_target(target: str | Path, *, static: bool = True) -> dict:
    path = Path(target)
    findings = []
    if path.is_dir():
        findings.extend(_check_project(path))
        tmp = None
        try:
            files = collect_project(path)
            tmp = _write_temp(files)
            inspect_artifact(tmp)
        except (BuildError, OSError, ValueError) as exc:
            findings.append({"level": "error", "code": "build", "message": str(exc)})
        finally:
            if tmp is not None:
                Path(tmp).unlink(missing_ok=True)
    elif path.is_file():
        try:
            inspect_artifact(path)
        except (OSError, ValueError) as exc:
            findings.append({"level": "error", "code": "inspect", "message": str(exc)})
    else:
        findings.append({"level": "error", "code": "missing", "message": f"Unknown target {path}"})
    if not static:
        findings.append(
            {
                "level": "info",
                "code": "dynamic-skipped",
                "message": "Dynamic editor and browser checks are reported separately from this static pass.",
            }
        )
    return {"ok": not any(item["level"] == "error" for item in findings), "findings": findings}


def _write_temp(files):
    import tempfile

    from smanp.plugins.build import _write_zip

    handle = tempfile.NamedTemporaryFile(suffix=".smanpplugin", delete=False)
    handle.close()
    dest = Path(handle.name)
    _write_zip(dest, files)
    return dest


def _check_project(root: Path) -> list[dict]:
    findings = []
    pyproject = root / "pyproject.toml"
    if not pyproject.is_file():
        return [{"level": "error", "code": "pyproject", "file": "pyproject.toml", "message": "Expected pyproject.toml"}]
    meta = tomllib.loads(pyproject.read_text(encoding="utf-8"))
    plugin_id = ((meta.get("tool") or {}).get("smanp") or {}).get("id")
    if not plugin_id:
        findings.append({"level": "error", "code": "plugin-id", "file": "pyproject.toml", "message": "Declare tool.smanp.id"})
    src = root / "src"
    if not src.is_dir():
        findings.append({"level": "error", "code": "src-layout", "message": "Expected a src layout"})
        return findings
    packages = [path.name for path in src.iterdir() if path.is_dir()]
    for path in src.rglob("*.py"):
        text = path.read_text(encoding="utf-8")
        try:
            tree = ast.parse(text)
        except SyntaxError as exc:
            findings.append(
                {
                    "level": "error",
                    "code": "syntax",
                    "file": str(path.relative_to(root)),
                    "line": exc.lineno,
                    "message": str(exc),
                }
            )
            continue
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.module:
                top = node.module.split(".", 1)[0]
                if top in packages and node.level == 0:
                    findings.append(
                        {
                            "level": "error",
                            "code": "absolute-self-import",
                            "file": str(path.relative_to(root)),
                            "line": node.lineno,
                            "message": f"Use a relative import instead of '{node.module}'.",
                        }
                    )
            if isinstance(node, ast.Import):
                for alias in node.names:
                    top = alias.name.split(".", 1)[0]
                    if top in packages:
                        findings.append(
                            {
                                "level": "error",
                                "code": "absolute-self-import",
                                "file": str(path.relative_to(root)),
                                "line": node.lineno,
                                "message": f"Use a relative import instead of '{alias.name}'.",
                            }
                        )
    readme = root / "README.md"
    if not readme.is_file():
        findings.append({"level": "warning", "code": "readme", "message": "Add a README that points to the calculation."})
    return findings
