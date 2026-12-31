import os

# Prefer offscreen for UI tests
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


import pytest


@pytest.fixture
def review_example_code(tmp_path, monkeypatch):
    """Explicit approval for known repository examples and their test edits."""
    from smanp.library import DecisionAPI

    monkeypatch.setattr("smanp.storage.approvals.approval_path", lambda: tmp_path / "grants.db")
    monkeypatch.setattr(DecisionAPI, "review", staticmethod(lambda items: True))
