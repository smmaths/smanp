from __future__ import annotations

from pathlib import Path

import pytest

pytest.importorskip("PySide6")

from PySide6.QtCore import QSettings, Qt
from PySide6.QtGui import QGuiApplication

from smanp.library import DecisionAPI
from smanp.ui.preferences import (
    AppPreferences,
    KEY_APPEARANCE,
    KEY_PREFER,
    KEY_STRONGLY,
    KEY_SUBNET_MODE,
    apply_appearance,
)


@pytest.fixture
def prefs(tmp_path, monkeypatch):
    path = str(tmp_path / "prefs.ini")
    settings = QSettings(path, QSettings.Format.IniFormat)
    return AppPreferences(settings)


def test_prefs_round_trip(prefs: AppPreferences) -> None:
    prefs.set_default_prefer(4.0)
    prefs.set_default_strongly_prefer(8.0)
    prefs.set_default_subnetwork_mode("v1")
    prefs.set_appearance("dark")
    assert prefs.default_prefer() == 4.0
    assert prefs.default_strongly_prefer() == 8.0
    assert prefs.default_subnetwork_mode() == "v1"
    assert prefs.appearance() == "dark"
    assert prefs.new_model_defaults() == {
        "prefer": 4.0,
        "strongly_prefer": 8.0,
        "subnetwork_mode": "v1",
    }


def test_recent_menu_entries_name_first_tooltip_full(tmp_path: Path) -> None:
    a = tmp_path / "models" / "Car.smanp"
    b = tmp_path / "other" / "Car.smanp"
    c = tmp_path / "Unique.smanp"
    a.parent.mkdir(parents=True)
    b.parent.mkdir(parents=True)
    a.write_text("x")
    b.write_text("x")
    c.write_text("x")
    missing = str(tmp_path / "Gone.smanp")

    rows = AppPreferences.recent_menu_entries([str(c), str(a), str(b), missing])
    assert rows[0][0] == "Unique.smanp"
    assert rows[0][1].endswith("Unique.smanp")
    assert rows[1][0].startswith("Car.smanp — ")
    assert "models" in rows[1][0]
    assert rows[2][0].startswith("Car.smanp — ")
    assert "other" in rows[2][0]
    assert rows[3][0] == "Gone.smanp (missing)"
    assert rows[3][1].endswith("Gone.smanp")


def test_recent_paths_survives_single_item_native_reload(tmp_path) -> None:
    """Native QSettings may reload a one-item list as a bare string."""
    conf = tmp_path / "recents.conf"
    writer = QSettings(str(conf), QSettings.Format.IniFormat)
    writer.setValue("recentFiles", ["/tmp/only.smanp"])
    writer.sync()
    # Simulate the bare-string reload Qt uses for a single native entry.
    reader = QSettings(str(conf), QSettings.Format.IniFormat)
    reader.setValue("recentFiles", "/tmp/only.smanp")
    reader.sync()
    prefs = AppPreferences(reader)
    assert prefs.recent_paths() == ["/tmp/only.smanp"]
    prefs.remember_path("/tmp/second.smanp")
    assert prefs.recent_paths()[0].endswith("second.smanp")
    assert "/tmp/only.smanp" in prefs.recent_paths()


def test_decision_api_new_applies_kwargs() -> None:
    api = DecisionAPI()
    api.new("Untitled", prefer=2.5, strongly_prefer=6.5, subnetwork_mode="v1")
    assert api.decision.prefer == 2.5
    assert api.decision.strongly_prefer == 6.5
    assert api.decision.subnetwork_mode == "v1"


def test_apply_appearance_sets_scheme(qapp) -> None:
    # Offscreen platforms may ignore Dark; just ensure the call does not raise.
    apply_appearance("light", app=qapp)
    assert qapp.styleSheet()
    apply_appearance("dark", app=qapp)
    assert "#171b22" in qapp.styleSheet()  # dark paper from theme-explorer
    apply_appearance("system", app=qapp)
    assert QGuiApplication.styleHints().colorScheme() in (
        Qt.ColorScheme.Light,
        Qt.ColorScheme.Dark,
        Qt.ColorScheme.Unknown,
    )


def test_keys_stable() -> None:
    assert KEY_PREFER == "defaultPrefer"
    assert KEY_STRONGLY == "defaultStronglyPrefer"
    assert KEY_SUBNET_MODE == "defaultSubnetworkMode"
    assert KEY_APPEARANCE == "appearance"
