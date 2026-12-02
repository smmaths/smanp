from __future__ import annotations

import os
from pathlib import Path

import pytest

from smanp.ipc.client import WindowUnreachable, call_open_window, find_open_window
from smanp.ipc.registry import find_window, register_window, unregister_window
from smanp.ipc.server import IpcServer


def test_registry_round_trip(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SMANP_IPC_DIR", str(tmp_path))
    path = tmp_path / "demo.smanp"
    path.write_text("x", encoding="utf-8")
    register_window(path=path, host="127.0.0.1", port=9999, pid=os.getpid())
    found = find_window(path)
    assert found is not None
    assert found["port"] == 9999
    assert find_open_window(str(path)) is not None
    unregister_window(path=path, pid=os.getpid())
    assert find_window(path) is None


def test_server_list_reports(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SMANP_IPC_DIR", str(tmp_path))
    path = tmp_path / "live.smanp"
    path.write_bytes(b"placeholder")

    reports = [{"id": "r1", "name": "Unsaved brief", "status": "none"}]

    def handler(req: dict) -> dict:
        assert req["op"] == "list-reports"
        return {"reports": reports, "via": "smanp-ui"}

    server = IpcServer(str(path), handler)
    server.start()
    try:
        result = call_open_window(str(path), {"op": "list-reports"})
        assert result["via"] == "smanp-ui"
        assert result["reports"][0]["name"] == "Unsaved brief"
    finally:
        server.stop()


def test_unreachable_window(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SMANP_IPC_DIR", str(tmp_path))
    path = tmp_path / "ghost.smanp"
    path.write_text("x", encoding="utf-8")
    register_window(path=path, host="127.0.0.1", port=1, pid=os.getpid())
    with pytest.raises(WindowUnreachable):
        call_open_window(str(path), {"op": "ping"}, timeout=0.5)
