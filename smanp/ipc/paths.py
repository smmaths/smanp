from __future__ import annotations

import os
import tempfile
from pathlib import Path


def normalize_package_path(path: str | Path) -> str:
    p = Path(path).expanduser()
    try:
        return str(p.resolve())
    except OSError:
        return str(p.absolute())


def ipc_runtime_dir() -> Path:
    base = os.environ.get("SMANP_IPC_DIR")
    if base:
        root = Path(base)
    elif os.name == "nt":
        # A process-specific directory hides the owner from the CLI.
        root = Path(os.environ.get("LOCALAPPDATA") or Path.home()) / "smanp" / "ipc"
    else:
        xdg = os.environ.get("XDG_RUNTIME_DIR")
        if xdg:
            root = Path(xdg) / "smanp"
        else:
            uid = getattr(os, "getuid", lambda: os.getpid())()
            root = Path(tempfile.gettempdir()) / f"smanp-ipc-{uid}"
    root.mkdir(parents=True, exist_ok=True)
    return root


def registry_path() -> Path:
    return ipc_runtime_dir() / "windows.json"
