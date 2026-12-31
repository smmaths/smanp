from __future__ import annotations

import json
import os
import tempfile
import zipfile
from pathlib import Path

from smanp.model.decision import Decision
from smanp.storage.approvals import ApprovalStore
from smanp.storage.gate import GateError, enforce
from smanp.storage.inspection import inspect_package

# 2: cluster comparisons are keyed by source cluster (was: source node).
SCHEMA_VERSION = 2
# Older clients would silently treat post-aggregation feeds as matrix inputs.
OUTPUT_VERSION = 3
# Plugin locks need a distinct schema so older readers refuse the file.
PLUGIN_VERSION = 4
READABLE_VERSIONS = (1, 2, OUTPUT_VERSION, PLUGIN_VERSION)
MODEL_JSON = "model.json"


def save_package(decision: Decision, path: str | Path) -> None:
    path = Path(path)
    if path.suffix != ".smanp":
        path = path.with_suffix(".smanp")
    path.parent.mkdir(parents=True, exist_ok=True)

    # Drop unlisted document/attachment bodies
    listed_docs = {d.id for d in decision.documents}
    listed_atts = {a.id for a in decision.attachments}
    decision.document_bodies = {
        k: v for k, v in decision.document_bodies.items() if k in listed_docs
    }
    decision.attachment_bytes = {
        k: v for k, v in decision.attachment_bytes.items() if k in listed_atts
    }

    for doc in decision.documents:
        if doc.id not in decision.document_bodies:
            raise ValueError(f"Missing document body for {doc.id}")
    for att in decision.attachments:
        if att.id not in decision.attachment_bytes:
            raise ValueError(f"Missing attachment bytes for {att.id}")

    payload = decision.to_dict()
    from smanp.storage.locks import build_locks, qualified_uses

    locks, members = build_locks(decision) if qualified_uses(decision) else ([], {})
    if locks:
        payload["version"] = PLUGIN_VERSION
        payload["plugins"] = locks
        payload["plugin_history"] = list(getattr(decision, "plugin_history", []) or [])
        if decision.package_snapshot is not None:
            payload["plugin_history"] = list(
                decision.package_snapshot.model.get("plugin_history")
                or payload["plugin_history"]
            )
    else:
        payload["version"] = OUTPUT_VERSION if decision.root.output else SCHEMA_VERSION
        payload.pop("plugins", None)
        payload.pop("plugin_history", None)

    fd, tmp_name = tempfile.mkstemp(suffix=".smanp", dir=str(path.parent))
    os.close(fd)
    tmp_path = Path(tmp_name)
    try:
        with zipfile.ZipFile(tmp_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            zf.writestr(MODEL_JSON, json.dumps(payload, indent=2) + "\n")
            for doc in decision.documents:
                zf.writestr(f"documents/{doc.id}.md", decision.document_bodies[doc.id])
            for att in decision.attachments:
                inner = f"attachments/{att.id}/{att.original_filename}"
                zf.writestr(inner, decision.attachment_bytes[att.id])
            for member, data in members.items():
                zf.writestr(member, data)
            from smanp.storage.priorities import MEMBER, dump_rows

            rows = dict(getattr(decision, "saved_priorities", {}) or {})
            if rows:
                zf.writestr(MEMBER, dump_rows(rows))
        # Never replace an existing file with a package outside our read limits.
        inspect_package(tmp_path)
        written = inspect_package(tmp_path)
        for requirement in written.plugins:
            if requirement.lock.get("source") == "official":
                if requirement.artifact is not None or "embedded" in requirement.lock:
                    raise ValueError("Official releases cannot be embedded")
        os.replace(tmp_path, path)
    finally:
        if tmp_path.exists():
            tmp_path.unlink(missing_ok=True)


def load_package(
    path: str | Path, *, approvals=None, review=None, review_package=None
) -> Decision:
    from smanp.plugins.store import attach_host, inspect_kwargs

    store = approvals or ApprovalStore()
    plugins = attach_host(store)
    snapshot = inspect_package(path, **inspect_kwargs(plugins, store))

    def confirm(items):
        approved = review_package(items, snapshot) if review_package else review(items)
        if approved is not True:
            return False
        if inspect_package(path, **inspect_kwargs(plugins, store)).files != snapshot.files:
            raise GateError(
                "decision_changed",
                "The package changed during review. Reopen it to review the new contents.",
            )
        return True

    enforce(
        store,
        path,
        snapshot.code,
        snapshot.plugins,
        review=confirm if review or review_package else None,
    )
    data = snapshot.model
    if data["version"] not in READABLE_VERSIONS:
        raise ValueError(
            f"Unsupported package version: {data['version']}. Update SMAnp."
        )
    from smanp.catalog import Catalog, Release

    catalog = Catalog()
    for requirement in snapshot.plugins:
        lock = requirement.lock
        catalog.pin(Release(lock["id"], lock["version"], lock["digest"]))
    from smanp.plugins.loader import bind_snapshot

    bind_snapshot(catalog, snapshot, store, path)
    decision = Decision._from_inspected_dict(data, catalog=catalog)
    decision.plugin_history = list(data.get("plugin_history") or [])
    if snapshot.plugins or "plugins/saved-priorities.json" in snapshot.files:
        decision.package_snapshot = snapshot
        from smanp.plugins.cases import check_artifact

        notes = []
        for requirement in snapshot.plugins:
            if requirement.artifact is None:
                continue
            try:
                store.require(requirement.artifact, decision=path)
            except PermissionError:
                continue
            notes.extend(check_artifact(requirement.artifact, plugins))
        decision.runtime_notes = notes
    if "plugins/saved-priorities.json" in snapshot.files:
        from smanp.storage.priorities import load_rows

        try:
            decision.saved_priorities = load_rows(snapshot.files)
        except (UnicodeError, ValueError, json.JSONDecodeError):
            decision.saved_priorities = {}
        decision.package_snapshot = snapshot
    for doc in decision.documents:
        member = f"documents/{doc.id}.md"
        decision.document_bodies[doc.id] = snapshot.files[member].decode("utf-8")

    for att in decision.attachments:
        member = f"attachments/{att.id}/{att.original_filename}"
        decision.attachment_bytes[att.id] = snapshot.files[member]
    return decision
