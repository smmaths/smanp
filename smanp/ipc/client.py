from __future__ import annotations

from smanp.storage.gate import GateError

import json
import socket
from typing import Any

from smanp.ipc.paths import normalize_package_path
from smanp.ipc.registry import find_window

_OPEN_MSG = (
    "This decision is open in smanp-ui, but the window did not answer. "
    "Close the window or retry; the CLI will not write the file while the app has it open."
)


class WindowUnreachable(RuntimeError):
    """Registry lists an open window, but the IPC call failed."""


def find_open_window(path: str) -> dict[str, Any] | None:
    return find_window(path)


def _recv_json(sock: socket.socket) -> dict[str, Any]:
    chunks: list[bytes] = []
    while True:
        data = sock.recv(65536)
        if not data:
            break
        chunks.append(data)
        if b"\n" in data:
            break
    raw = b"".join(chunks).split(b"\n", 1)[0]
    if not raw:
        raise ConnectionError("empty IPC response")
    obj = json.loads(raw.decode("utf-8"))
    if not isinstance(obj, dict):
        raise ConnectionError("invalid IPC response")
    return obj


def call_open_window(path: str, request: dict[str, Any], *, timeout: float = 60.0) -> dict[str, Any]:
    """Call the live window for ``path``.

    Returns the response ``result`` payload.
    Raises ``WindowUnreachable`` if a window is registered but does not answer.
    Raises ``LookupError`` if no window has the path open.
    """
    path_s = normalize_package_path(path)
    entry = find_window(path_s)
    if entry is None:
        raise LookupError(f"No smanp-ui window has {path_s} open")
    payload = dict(request)
    payload["path"] = path_s
    try:
        with socket.create_connection((entry["host"], int(entry["port"])), timeout=timeout) as sock:
            sock.sendall((json.dumps(payload, ensure_ascii=False) + "\n").encode("utf-8"))
            sock.settimeout(timeout)
            response = _recv_json(sock)
    except OSError as exc:
        raise WindowUnreachable(_OPEN_MSG) from exc
    if not response.get("ok"):
        err = response.get("error") or "IPC request failed"
        if isinstance(err, dict):
            raise GateError(**err)
        raise RuntimeError(str(err))
    result = response.get("result")
    if not isinstance(result, dict):
        return {}
    return result
