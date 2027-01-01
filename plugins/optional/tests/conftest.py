"""Isolate installed releases, trust decisions and IPC from the developer profile."""

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


@pytest.fixture(autouse=True)
def isolated_profile(tmp_path, monkeypatch):
    monkeypatch.setenv("SMANP_IPC_DIR", str(tmp_path / "ipc"))
    monkeypatch.setattr(
        "smanp.storage.approvals.approval_path", lambda: tmp_path / "approvals.db"
    )
