"""Linux (.desktop + shared-mime-info), macOS (Info.plist), and FileOpen routing."""

from __future__ import annotations

import configparser
import plistlib
import re
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest
from PySide6.QtCore import QEvent
from PySide6.QtGui import QFileOpenEvent

from smanp.ui.file_open import FileOpenRouter

ROOT = Path(__file__).resolve().parents[1]
MIME_TYPE = "application/x-smanp"
UTI = "com.smmaths.smanp.decision"


# --- Linux -----------------------------------------------------------------


def _desktop_entry() -> configparser.SectionProxy:
    parser = configparser.ConfigParser(interpolation=None)  # Exec uses %f
    parser.optionxform = str  # keep key case (Exec, MimeType)
    parser.read(ROOT / "packaging/linux/smanp.desktop", encoding="utf-8")
    return parser["Desktop Entry"]


def test_desktop_entry_execs_with_file_argument() -> None:
    entry = _desktop_entry()
    assert entry["Exec"] == "/usr/bin/smanp-ui %f"


def test_desktop_entry_declares_mime_type() -> None:
    entry = _desktop_entry()
    types = [t for t in entry["MimeType"].split(";") if t]
    assert MIME_TYPE in types


def test_mime_package_defines_smanp_glob() -> None:
    tree = ET.parse(ROOT / "packaging/linux/smanp.xml")
    ns = {"m": "http://www.freedesktop.org/standards/shared-mime-info"}
    mime = tree.find(f"m:mime-type[@type='{MIME_TYPE}']", ns)
    assert mime is not None
    globs = [g.get("pattern") for g in mime.findall("m:glob", ns)]
    assert globs == ["*.smanp"]


def test_deb_installs_mime_and_desktop_files() -> None:
    script = (ROOT / "packaging/build-deb.sh").read_text(encoding="utf-8")
    assert "packaging/linux/smanp.desktop" in script
    assert "usr/share/mime/packages/smanp.xml" in script
    assert "shared-mime-info" in script
    assert "update-mime-database /usr/share/mime" in script


# --- macOS -----------------------------------------------------------------


def _info_plist(version: str = "9.9.9") -> dict:
    raw = (ROOT / "packaging/macos/Info.plist.in").read_text(encoding="utf-8")
    rendered = raw.replace("@VERSION@", version)
    return plistlib.loads(rendered.encode("utf-8"))


def test_info_plist_renders_version() -> None:
    info = _info_plist("1.2.3")
    assert info["CFBundleShortVersionString"] == "1.2.3"
    assert info["CFBundleVersion"] == "1.2.3"


def test_info_plist_exports_smanp_uti() -> None:
    exported = _info_plist()["UTExportedTypeDeclarations"]
    decl = next(d for d in exported if d["UTTypeIdentifier"] == UTI)
    assert decl["UTTypeTagSpecification"]["public.filename-extension"] == ["smanp"]
    assert "public.data" in decl["UTTypeConformsTo"]


def test_info_plist_claims_smanp_as_editor_document() -> None:
    docs = _info_plist()["CFBundleDocumentTypes"]
    assert any(
        UTI in d["LSItemContentTypes"] and d["CFBundleTypeRole"] == "Editor" for d in docs
    )


def test_build_macos_renders_info_plist_template() -> None:
    script = (ROOT / "packaging/build-macos-app.sh").read_text(encoding="utf-8")
    assert "macos/Info.plist.in" in script
    assert re.search(r"sed .*@VERSION@", script)


# --- FileOpen routing --------------------------------------------------------


def test_router_queues_until_bound_then_replays_in_order() -> None:
    router = FileOpenRouter()
    router.request("first.smanp")
    router.request("second.smanp")
    opened: list[str] = []
    router.bind(opened.append)
    assert opened == ["first.smanp", "second.smanp"]
    router.request("third.smanp")
    assert opened[-1] == "third.smanp"


def test_router_handles_macos_file_open_event() -> None:
    router = FileOpenRouter()
    opened: list[str] = []
    router.bind(opened.append)
    event = QFileOpenEvent("/Users/me/Model.smanp")
    assert router.eventFilter(None, event) is True
    assert opened == ["/Users/me/Model.smanp"]


def test_router_queues_file_open_event_before_bind() -> None:
    router = FileOpenRouter()
    router.eventFilter(None, QFileOpenEvent("/tmp/early.smanp"))
    opened: list[str] = []
    router.bind(opened.append)
    assert opened == ["/tmp/early.smanp"]


def test_router_ignores_other_events() -> None:
    router = FileOpenRouter()
    opened: list[str] = []
    router.bind(opened.append)
    event = QEvent(QEvent.Type.Resize)
    assert router.eventFilter(None, event) is False
    assert opened == []
