from __future__ import annotations

from smanp.storage.gate import GateError

import json
import socket
import threading
from collections.abc import Callable
from typing import Any

from smanp.ipc.paths import normalize_package_path
from smanp.ipc.registry import register_window, unregister_window

Handler = Callable[[dict[str, Any]], dict[str, Any]]


class IpcServer:
    """Localhost TCP server that registers an open package path for the CLI."""

    def __init__(self, path: str, handler: Handler) -> None:
        self.path = normalize_package_path(path)
        self._handler = handler
        self._sock: socket.socket | None = None
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()
        self.host = "127.0.0.1"
        self.port = 0

    def start(self) -> None:
        if self._thread is not None:
            return
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        sock.bind((self.host, 0))
        sock.listen(8)
        sock.settimeout(0.5)
        self._sock = sock
        self.port = int(sock.getsockname()[1])
        register_window(path=self.path, host=self.host, port=self.port)
        self._stop.clear()
        self._thread = threading.Thread(target=self._serve, name="smanp-ipc", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        unregister_window(path=self.path)
        sock = self._sock
        self._sock = None
        if sock is not None:
            try:
                sock.close()
            except OSError:
                pass
        thread = self._thread
        self._thread = None
        if thread is not None and thread.is_alive():
            thread.join(timeout=2.0)

    def _serve(self) -> None:
        assert self._sock is not None
        while not self._stop.is_set():
            try:
                conn, _addr = self._sock.accept()
            except socket.timeout:
                continue
            except OSError:
                break
            threading.Thread(
                target=self._handle_conn,
                args=(conn,),
                name="smanp-ipc-conn",
                daemon=True,
            ).start()

    def _handle_conn(self, conn: socket.socket) -> None:
        try:
            with conn:
                raw = b""
                conn.settimeout(60.0)
                while b"\n" not in raw:
                    chunk = conn.recv(65536)
                    if not chunk:
                        break
                    raw += chunk
                if not raw:
                    return
                line = raw.split(b"\n", 1)[0]
                try:
                    request = json.loads(line.decode("utf-8"))
                except (UnicodeDecodeError, json.JSONDecodeError) as exc:
                    self._send(conn, {"ok": False, "error": f"invalid JSON: {exc}"})
                    return
                if not isinstance(request, dict):
                    self._send(conn, {"ok": False, "error": "request must be an object"})
                    return
                req_path = request.get("path")
                if req_path and normalize_package_path(req_path) != self.path:
                    self._send(
                        conn,
                        {
                            "ok": False,
                            "error": (
                                f"This window has {self.path} open, "
                                f"not {normalize_package_path(req_path)}"
                            ),
                        },
                    )
                    return
                try:
                    result = self._handler(request)
                    self._send(conn, {"ok": True, "result": result})
                except GateError as exc:
                    self._send(conn, {"ok": False, "error": exc.payload})
                except Exception as exc:  # noqa: BLE001 — surface to CLI
                    self._send(conn, {"ok": False, "error": str(exc)})
        except OSError:
            return

    @staticmethod
    def _send(conn: socket.socket, payload: dict[str, Any]) -> None:
        conn.sendall((json.dumps(payload, ensure_ascii=False) + "\n").encode("utf-8"))
