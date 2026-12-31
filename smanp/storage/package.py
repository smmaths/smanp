from __future__ import annotations

import json
import os
import tempfile
import zipfile
from pathlib import Path

from smanp.model.decision import Decision

# 2: cluster comparisons are keyed by source cluster (was: source node).
SCHEMA_VERSION = 2
# Older clients would silently treat post-aggregation feeds as matrix inputs.
OUTPUT_VERSION = 3
READABLE_VERSIONS = (1, 2, OUTPUT_VERSION)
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
    payload["version"] = OUTPUT_VERSION if decision.root.output else SCHEMA_VERSION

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
        os.replace(tmp_path, path)
    finally:
        if tmp_path.exists():
            tmp_path.unlink(missing_ok=True)


def load_package(path: str | Path) -> Decision:
    path = Path(path)
    with zipfile.ZipFile(path, "r") as zf:
        names = set(zf.namelist())
        if MODEL_JSON not in names:
            raise ValueError("Package missing model.json")
        data = json.loads(zf.read(MODEL_JSON).decode("utf-8"))
        if int(data.get("version", 0)) not in READABLE_VERSIONS:
            raise ValueError(f"Unsupported package version: {data.get('version')}")
        decision = Decision.from_dict(data)

        for doc in decision.documents:
            member = f"documents/{doc.id}.md"
            if member not in names:
                raise ValueError(f"Listed document missing from package: {doc.id}")
            decision.document_bodies[doc.id] = zf.read(member).decode("utf-8")

        for att in decision.attachments:
            member = f"attachments/{att.id}/{att.original_filename}"
            if member not in names:
                raise ValueError(f"Listed attachment missing from package: {att.id}")
            decision.attachment_bytes[att.id] = zf.read(member)

        # Ignore unlisted files inside the zip
    return decision
