from __future__ import annotations

import json
import os
import time
from pathlib import Path
from typing import Any

from smanp.ipc.paths import normalize_package_path, registry_path

_LOCK_SUFFIX = ".lock"


def _pid_alive(pid: int) -> bool:
    if pid <= 0:
        return False
    if os.name == "nt":
        # On Windows os.kill(pid, 0) can terminate the target.
        import ctypes
        from ctypes import wintypes

        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel.OpenProcess.restype = wintypes.HANDLE
        kernel.WaitForSingleObject.argtypes = (wintypes.HANDLE, wintypes.DWORD)
        kernel.CloseHandle.argtypes = (wintypes.HANDLE,)
        handle = kernel.OpenProcess(0x00100000, False, pid)  # SYNCHRONIZE
        if not handle:
            return ctypes.get_last_error() != 87  # ERROR_INVALID_PARAMETER
        try:
            return kernel.WaitForSingleObject(handle, 0) != 0
        finally:
            kernel.CloseHandle(handle)
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except OSError:
        return False
    return True


def _read_raw(path: Path) -> list[dict[str, Any]]:
    if not path.is_file():
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return []
    windows = data.get("windows", data if isinstance(data, list) else [])
    if not isinstance(windows, list):
        return []
    return [w for w in windows if isinstance(w, dict)]


def _write_raw(path: Path, windows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps({"windows": windows}, indent=2), encoding="utf-8")
    tmp.replace(path)


def _with_lock(fn):
    def wrapped(*args, **kwargs):
        path = registry_path()
        lock = Path(str(path) + _LOCK_SUFFIX)
        path.parent.mkdir(parents=True, exist_ok=True)
        deadline = time.time() + 5.0
        fd = None
        while True:
            try:
                fd = os.open(str(lock), os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o644)
                break
            except FileExistsError:
                if time.time() > deadline:
                    # Stale lock: take over.
                    try:
                        lock.unlink(missing_ok=True)
                    except OSError:
                        pass
                    deadline = time.time() + 5.0
                time.sleep(0.05)
        try:
            os.write(fd, str(os.getpid()).encode())
            return fn(*args, **kwargs)
        finally:
            os.close(fd)
            try:
                lock.unlink(missing_ok=True)
            except OSError:
                pass

    return wrapped


def _prune(windows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for w in windows:
        try:
            pid = int(w.get("pid", 0))
        except (TypeError, ValueError):
            continue
        if not _pid_alive(pid):
            continue
        path = w.get("path")
        host = w.get("host")
        port = w.get("port")
        if not path or not host or port is None:
            continue
        out.append(
            {
                "pid": pid,
                "path": normalize_package_path(path),
                "host": str(host),
                "port": int(port),
            }
        )
    return out


@_with_lock
def register_window(*, path: str | Path, host: str, port: int, pid: int | None = None) -> None:
    path_s = normalize_package_path(path)
    pid_i = int(pid if pid is not None else os.getpid())
    windows = _prune(_read_raw(registry_path()))
    windows = [w for w in windows if not (w["pid"] == pid_i and w["path"] == path_s)]
    windows.append({"pid": pid_i, "path": path_s, "host": host, "port": int(port)})
    _write_raw(registry_path(), windows)


@_with_lock
def unregister_window(*, path: str | Path | None = None, pid: int | None = None) -> None:
    pid_i = int(pid if pid is not None else os.getpid())
    windows = _prune(_read_raw(registry_path()))
    if path is None:
        windows = [w for w in windows if w["pid"] != pid_i]
    else:
        path_s = normalize_package_path(path)
        windows = [
            w for w in windows if not (w["pid"] == pid_i and w["path"] == path_s)
        ]
    _write_raw(registry_path(), windows)


@_with_lock
def find_window(path: str | Path) -> dict[str, Any] | None:
    path_s = normalize_package_path(path)
    windows = _prune(_read_raw(registry_path()))
    _write_raw(registry_path(), windows)
    matches = [w for w in windows if w["path"] == path_s]
    if len(matches) > 1:
        raise RuntimeError("Multiple windows own this decision. Close duplicate windows first.")
    return matches[0] if matches else None
