from __future__ import annotations

import threading
from typing import Any

from PySide6.QtCore import QObject, QTimer

from smanp.ipc.server import IpcServer
from smanp.library import DecisionAPI


class IpcBridge(QObject):
    """Owns the IPC server and runs handlers on the Qt GUI thread."""

    def __init__(self, window: Any, api: DecisionAPI) -> None:
        super().__init__(window)
        self._window = window
        self.api = api
        self._server: IpcServer | None = None

    def sync_path(self, path: str | None) -> None:
        from smanp.ipc.paths import normalize_package_path

        if path is None:
            self.stop()
            return
        path_s = normalize_package_path(path)
        if self._server is not None and self._server.path == path_s:
            return
        self.stop()
        self._server = IpcServer(path_s, self._dispatch)
        self._server.start()

    def stop(self) -> None:
        if self._server is not None:
            self._server.stop()
            self._server = None

    def _dispatch(self, request: dict[str, Any]) -> dict[str, Any]:
        box: dict[str, Any] = {}
        done = threading.Event()

        def run() -> None:
            try:
                box["result"] = self._handle(request)
            except Exception as exc:  # noqa: BLE001
                box["error"] = exc
            finally:
                done.set()

        # Bind to this QObject so the callable runs on the GUI thread.
        QTimer.singleShot(0, self, run)
        if not done.wait(timeout=120.0):
            raise TimeoutError("smanp-ui did not finish the IPC request in time")
        if "error" in box:
            raise box["error"]
        return box.get("result") or {}

    def _handle(self, request: dict[str, Any]) -> dict[str, Any]:
        self.api.require_approved()
        op = str(request.get("op") or "")
        if self.api.decision.package_snapshot is not None and op in (
            "add-report", "set-report-instructions", "add-report-attachment"
        ):
            raise ValueError("Saving plugin models requires plugin package writing support.")
        if op == "ping":
            return {
                "path": str(self.api.path) if self.api.path else None,
                "dirty": bool(getattr(self._window, "_dirty", False)),
                "name": self.api.decision.name,
            }
        if op == "list-reports":
            rows = []
            for r in self.api.list_reports():
                st = self.api.get_report_status(r.id)
                rows.append(
                    {
                        "id": r.id,
                        "name": r.name,
                        "status": st.kind,
                        "label": st.label,
                        "files": [f.name for f in r.files],
                        "instructions_changed_at": r.instructions_changed_at,
                    }
                )
            return {
                "model_changed_at": self.api.decision.model_changed_at,
                "reports": rows,
                "via": "smanp-ui",
            }
        if op == "report-instructions":
            report = request.get("report")
            if not report:
                raise ValueError("report is required")
            return {"text": self.api.report_instructions(str(report)), "via": "smanp-ui"}
        if op == "add-report":
            name = request.get("name")
            if not name:
                raise ValueError("name is required")
            item = self.api.add_report(
                str(name),
                template_id=request.get("template"),
            )
            self._save_and_refresh()
            return {**item.to_dict(), "via": "smanp-ui"}
        if op == "set-report-instructions":
            report = request.get("report")
            text = request.get("text")
            if not report:
                raise ValueError("report is required")
            if text is None:
                raise ValueError("text is required")
            item = self.api.get_report(str(report))
            self.api.set_report_instructions(item.id, str(text))
            self._save_and_refresh()
            return {"ok": True, "via": "smanp-ui"}
        if op == "add-report-attachment":
            report = request.get("report")
            name = request.get("name")
            file_path = request.get("file")
            if not report or not name or not file_path:
                raise ValueError("report, name, and file are required")
            item = self.api.get_report(str(report))
            rf = self.api.add_report_attachment(
                item.id, str(name), file_path=str(file_path)
            )
            self._save_and_refresh()
            return {**rf.to_dict(), "via": "smanp-ui"}
        raise ValueError(f"Unsupported IPC op: {op}")

    def _save_and_refresh(self) -> None:
        if self.api.path is None:
            raise RuntimeError("Window has no saved package path")
        self.api.save()
        # Keep the window's remembered disk state in sync (future file watcher).
        remember = getattr(self._window, "_remember_path", None)
        if callable(remember):
            remember(self.api.path)
        set_dirty = getattr(self._window, "_set_dirty", None)
        if callable(set_dirty):
            set_dirty(False)
        panel = getattr(self._window, "reports_panel", None)
        if panel is not None and hasattr(panel, "refresh"):
            panel.refresh()
        sync = getattr(self._window, "_sync_identity", None)
        if callable(sync):
            sync()
