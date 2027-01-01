"""Per-user decisions about inspected code. No plugin execution or Qt settings."""

from __future__ import annotations

import os
import re
import sqlite3
import sys
from contextlib import closing, contextmanager
from pathlib import Path
from typing import Literal

from .archive import InspectionError, metadata
from .inspection import Artifact, Catalog, CodeBlock, artifact_digest, code_digest

Status = Literal["unapproved", "decision", "installed", "official", "revoked"]
Subject = Artifact | CodeBlock
_GLOBAL = ""  # Canonical absolute decision paths are never empty.


def approval_path() -> Path:
    """Use the same local user directory regardless of the launching application."""
    if sys.platform == "darwin":
        root = Path.home() / "Library" / "Application Support"
    elif sys.platform == "win32":
        root = Path(os.environ.get("LOCALAPPDATA", ""))
        if not root.is_absolute():
            root = Path.home() / "AppData" / "Local"
    else:
        root = Path(os.environ.get("XDG_CONFIG_HOME", ""))
        if not root.is_absolute():
            root = Path.home() / ".config"
    return root / "smanp" / "approvals.sqlite3"


def _scope(path: str | Path) -> str:
    return os.path.normcase(str(Path(path).expanduser().resolve()))


def _verify(item: Subject) -> str:
    """A frozen inspection record can still contain mutable dictionaries."""
    if isinstance(item, CodeBlock):
        actual = code_digest(item.role, item.text)
    elif isinstance(item, Artifact):
        actual = artifact_digest(item.files)
        if item.manifest != metadata(item.files, "manifest.json"):
            raise InspectionError("Plugin metadata changed after inspection")
    else:
        raise TypeError("Approval requires inspected source or an artifact")
    if actual != item.digest:
        raise InspectionError("Content changed after inspection")
    return actual


class ApprovalStore:
    """Read committed state afresh on each check, including across processes."""

    def __init__(
        self,
        path: Path | None = None,
        *,
        catalog: Catalog | None = None,
        distribution_sources: dict[tuple[str, str], Path] | None = None,
    ):
        self.path = path if path is not None else approval_path()
        # Supplied by the host distribution only, never the decision's lock.
        self._provided_catalog = dict(catalog or {})
        self._provided_sources = dict(distribution_sources or {})
        self._catalog = self._provided_catalog.copy()
        self.distribution_sources = self._provided_sources.copy()

    def refresh_host(self, catalog, sources):
        """Replace transient discovery results while preserving explicit host inputs."""
        self._catalog = self._provided_catalog.copy() or dict(catalog)
        self.distribution_sources = {**sources, **self._provided_sources}

    @contextmanager
    def _connection(self):
        self.path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("""CREATE TABLE IF NOT EXISTS approvals (
                digest TEXT NOT NULL,
                scope TEXT NOT NULL,
                allowed INTEGER NOT NULL CHECK (allowed IN (0, 1)),
                PRIMARY KEY (digest, scope)
            )""")
            yield db

    def approve(self, item: Subject, *, digest: str, decision: str | Path) -> None:
        """Grant only for this decision, using the digest the user reviewed."""
        self._grant(item, digest, _scope(decision))

    def approve_installed(self, artifact: Artifact, *, digest: str) -> None:
        """Only an explicitly confirmed plugin installation may grant user-wide trust."""
        if not isinstance(artifact, Artifact):
            raise TypeError("Only plugins can receive installed trust")
        self._grant(artifact, digest, _GLOBAL)

    def _grant(self, item: Subject, digest: str, scope: str) -> None:
        if _verify(item) != digest:
            raise InspectionError("Approval digest does not match reviewed content")
        with self._connection() as db:
            db.execute(
                "INSERT OR REPLACE INTO approvals VALUES (?, ?, 1)", (digest, scope)
            )

    def revoke(self, digest: str, *, decision: str | Path | None = None) -> None:
        """An explicit denial also overrides automatic distribution trust."""
        if not re.fullmatch(r"sha256:[0-9a-f]{64}", digest):
            raise ValueError("Invalid approval digest")
        scope = _GLOBAL if decision is None else _scope(decision)
        with self._connection() as db:
            if decision is None:
                db.execute("DELETE FROM approvals WHERE digest = ?", (digest,))
            db.execute(
                "INSERT OR REPLACE INTO approvals VALUES (?, ?, 0)", (digest, scope)
            )

    def _rules(self, decision: str | Path | None) -> dict[tuple[str, str], int]:
        try:
            self.path.stat()
        except FileNotFoundError:
            return {}
        scope = _GLOBAL if decision is None else _scope(decision)
        with self._connection() as db:
            rows = db.execute(
                "SELECT digest, scope, allowed FROM approvals WHERE scope IN (?, ?)",
                (_GLOBAL, scope),
            )
            return {(digest, path): allowed for digest, path, allowed in rows}

    @property
    def catalog(self) -> Catalog:
        return self._catalog.copy()

    def status(self, item: Subject, *, decision: str | Path | None = None) -> Status:
        digest = _verify(item)
        rules = self._rules(decision)
        if decision is not None:
            local = rules.get((digest, _scope(decision)))
            if local is not None:
                return "decision" if local else "revoked"
        user = rules.get((digest, _GLOBAL))
        if user == 0:
            return "revoked"
        if isinstance(item, Artifact):
            key = (item.manifest["id"], item.manifest["version"])
            if self._catalog.get(key) == digest:
                return "official"
            if user == 1:
                return "installed"
        return "unapproved"

    def require(self, item: Subject, *, decision: str | Path | None = None) -> None:
        status = self.status(item, decision=decision)
        if status in ("unapproved", "revoked"):
            raise PermissionError(f"Code {status}: {item.digest}")

    def check_revocations(self, decision: str | Path | None, digests: set[str]) -> None:
        """Check for explicit denials of distribution releases."""
        if not digests:
            return
        rules = self._rules(decision)
        scope = _GLOBAL if decision is None else _scope(decision)
        for digest in digests:
            if rules.get((digest, scope), rules.get((digest, _GLOBAL))) == 0:
                raise PermissionError(f"Code revoked: {digest}")
