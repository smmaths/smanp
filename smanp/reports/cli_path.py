"""Resolve the ``smanp`` CLI path for agent prompts.

When the desktop app is running, the real launcher path is remembered before
``argv[0]`` is rewritten for the window manager. Prompts then prefer the
sibling ``smanp`` next to ``smanp-ui`` so agents do not depend on PATH.
"""

from __future__ import annotations

import shutil
import sys
from pathlib import Path

_running_binary: str | None = None


def remember_running_binary(argv0: str | None) -> None:
    """Record the process launcher path (call before rewriting ``sys.argv[0]``)."""
    global _running_binary
    if not argv0:
        return
    try:
        path = Path(argv0).expanduser()
        if not path.is_absolute():
            # Relative names: try PATH, else resolve against cwd.
            found = shutil.which(argv0)
            path = Path(found) if found else Path.cwd() / path
        _running_binary = str(path.resolve())
    except OSError:
        _running_binary = argv0


def running_binary() -> str | None:
    return _running_binary


def resolve_smanp_cli() -> str:
    """Absolute path to ``smanp`` when known; otherwise a usable invocation string."""
    if _running_binary:
        path = Path(_running_binary)
        stem = path.name.lower()
        # Strip Windows extensions for comparison.
        for ext in (".exe", ".cmd", ".bat"):
            if stem.endswith(ext):
                stem = stem[: -len(ext)]
                break
        if stem == "smanp":
            return str(path)
        if stem in ("smanp-ui", "smanp_ui"):
            for sibling_name in ("smanp", "smanp.exe", "smanp.cmd", "smanp.bat"):
                sibling = path.with_name(sibling_name)
                if sibling.is_file():
                    try:
                        return str(sibling.resolve())
                    except OSError:
                        return str(sibling)
        # ``python -m smanp.ui.app`` / script path: prefer same interpreter.
        if stem.endswith(".py") or "python" in stem:
            return f"{sys.executable} -m smanp.cli.main"

    which = shutil.which("smanp")
    if which:
        try:
            return str(Path(which).resolve())
        except OSError:
            return which

    # Last resort: module form with this interpreter (works for editable installs).
    return f"{sys.executable} -m smanp.cli.main"
