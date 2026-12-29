"""Application stylesheet template filled from theme tokens."""

from __future__ import annotations

from smanp.ui.theme import LIGHT

_STYLESHEET_TEMPLATE = """
QMainWindow, QWidget#centralRoot {
  background: {paper};
  color: {ink};
  font-family: "Segoe UI", system-ui, sans-serif;
  font-size: 13px;
}
QWidget#rail {
  background: {rail};
  color: {rail_ink};
}
QWidget#subbar {
  background: {surface};
  border-bottom: 1px solid {line};
}
QPushButton#subPill {
  background: transparent;
  color: {muted};
  border: none;
  border-radius: 999px;
  padding: 6px 12px;
}
QPushButton#subPill:checked {
  background: {accent_soft};
  color: {accent};
  font-weight: 650;
}
QWidget#menuBarRow {
  background: {surface};
  border-bottom: 1px solid {line};
}
QMenuBar {
  background: transparent;
  padding: 0 4px;
  border: none;
  color: {ink};
}
QMenuBar::item {
  background: transparent;
  padding: 4px 10px;
  border-radius: 4px;
  color: {ink};
}
QMenuBar::item:selected {
  background: {surface_2};
}
QMenu {
  background: {surface};
  color: {ink};
  border: 1px solid {line_strong};
}
QMenu::item {
  padding: 6px 24px 6px 12px;
  background: transparent;
  color: {ink};
}
QMenu::item:selected {
  background: {accent_soft};
  color: {accent};
}
QMenu::separator {
  height: 1px;
  background: {line};
  margin: 4px 8px;
}
QWidget#docSlot {
  background: transparent;
}
QLabel#appTitle {
  font-size: 13px;
  font-weight: 650;
  color: {ink};
}
QLabel#appSubtitle {
  color: {muted};
  font-size: 12px;
}
QLabel#sheetTitle {
  font-size: 20px;
  font-weight: 650;
  color: {ink};
}
QLabel#sheetLead {
  color: {muted};
  font-size: 13px;
}
QLabel#fieldLabel a, QLabel#hintLabel a, QLabel#sheetLead a, QLabel#cascadeLabel a {
  color: {accent};
}
QFrame#card, QFrame#qCard {
  background: {surface};
  border: 1px solid {line};
  border-radius: 12px;
}
QLabel#qHeadLeft, QLabel#qHeadRight {
  font-size: 14px;
  font-weight: 700;
  color: {ink};
}
QLabel#qHeadOr {
  color: {muted};
  font-size: 12px;
  font-weight: 650;
  text-transform: uppercase;
  letter-spacing: 0.04em;
}
QLabel#qEnds {
  color: {muted};
  font-size: 11px;
}
QFrame#likertCell {
  background: {paper};
  border: 1px solid {line};
  border-radius: 10px;
}
QFrame#likertCell:hover {
  border-color: {likert_hover_border};
}
QFrame#likertCell[checked="true"] {
  background: {accent_soft};
  border-color: {likert_checked_border};
}
QLabel#likertTitle {
  font-size: 11px;
  font-weight: 700;
  color: {ink};
  line-height: 1.25;
}
QFrame#likertCell[checked="true"] QLabel#likertTitle {
  color: {accent};
}
QLabel#likertCaption {
  font-size: 11px;
  font-weight: 500;
  color: {muted};
  line-height: 1.25;
}
QFrame#likertCell[checked="true"] QLabel#likertCaption {
  color: {accent};
  font-weight: 650;
}
QFrame#viewToggleWrap {
  border: 1px solid {line_dashed};
  border-radius: 999px;
  background: {surface};
}
QPushButton#modeToggle {
  background: {surface_2};
  border: none;
  border-radius: 999px;
  padding: 5px 12px;
  color: {muted};
}
QPushButton#modeToggle:checked {
  background: {surface};
  color: {ink};
  font-weight: 650;
}
QPushButton#pill {
  background: {accent_soft};
  color: {accent};
  border: 1px solid {accent_border};
  border-radius: 999px;
  padding: 6px 12px 6px 14px;
  font-size: 13px;
  font-weight: 650;
  text-align: left;
}
QPushButton#pill:hover {
  background: {pill_hover};
}
QPushButton#pill:disabled {
  color: {disabled_text};
  background: {disabled_fill};
  border-color: {line};
}
QPushButton#primary {
  background: {accent};
  color: {on_accent};
  border: none;
  border-radius: 8px;
  padding: 8px 12px;
}
QPushButton#primary:hover {
  background: {accent_hover};
}
QPushButton#primary:pressed {
  background: {accent_pressed};
}
QToolButton#addButton {
  background: {accent};
  color: {on_accent};
  border: none;
  border-radius: 16px;
  min-width: 32px;
  max-width: 32px;
  min-height: 32px;
  max-height: 32px;
  font-size: 20px;
  font-weight: 500;
  padding: 0;
}
QToolButton#addButton:hover {
  background: {accent_hover};
}
QToolButton#addButton:pressed {
  background: {accent_pressed};
}
QLineEdit, QTextEdit, QPlainTextEdit, QComboBox, QSpinBox, QDoubleSpinBox {
  background: {surface};
  color: {ink};
  border: 1px solid {line};
  border-radius: 8px;
  padding: 6px 8px;
}
QLineEdit:disabled, QTextEdit:disabled, QPlainTextEdit:disabled,
QComboBox:disabled, QSpinBox:disabled, QDoubleSpinBox:disabled {
  color: {disabled_text};
  background: {disabled_fill};
}
QTableWidget#synthMatrix {
  background: {surface};
  color: {ink};
  border: 1px solid {line};
  border-radius: 12px;
  gridline-color: {line};
  font-variant-numeric: tabular-nums;
}
QTableWidget#synthMatrix::item {
  padding: 4px 6px;
}
QListWidget, QTableWidget {
  background: {surface};
  color: {ink};
  border: 1px solid {line};
  border-radius: 10px;
}
QWidget#configNav {
  background: {surface_2};
  border-right: 1px solid {line};
}
QListWidget#configNavList {
  background: transparent;
  border: none;
  border-radius: 0;
  outline: none;
  padding: 2px 0;
}
QListWidget#configNavList::item {
  padding: 8px 10px;
  border-radius: 8px;
  margin: 1px 0;
  color: {ink};
}
QListWidget#configNavList::item:selected {
  background: {accent_soft};
  color: {accent};
  font-weight: 650;
}
QListWidget#configNavList::item:hover:!selected {
  background: {nav_hover};
}
QWidget#configStack {
  background: {paper};
}
QStatusBar {
  background: {surface};
  color: {muted};
}
QFrame#cascadeBar {
  background: {surface};
  border-bottom: 1px solid {line};
}
QLabel#cascadeLabel {
  font-size: 11px;
  font-weight: 650;
  letter-spacing: 0.04em;
  color: {muted};
}
QWidget#judgmentsPane {
  background: {paper};
  border-right: 1px solid {line};
}
QWidget#prioritiesPane {
  background: {surface};
}
QPushButton#viewToggle {
  background: transparent;
  border: none;
  border-right: 1px solid {line_dashed};
  border-radius: 0;
  padding: 6px 14px;
  color: {muted};
  font-size: 12px;
  font-weight: 650;
}
QPushButton#viewToggle[last="true"] {
  border-right: none;
}
QPushButton#viewToggle:checked {
  background: {accent_soft};
  color: {accent};
}
QToolButton#scaleToggle {
  background: {surface};
  color: {ink};
  border: 1px solid {line};
  border-radius: 12px;
  padding: 10px 12px;
  font-weight: 700;
  text-align: left;
}
QPushButton#synthCard {
  background: {paper};
  color: {ink};
  border: 1px solid {line};
  border-radius: 10px;
  padding: 10px 12px;
  text-align: left;
}
QPushButton#synthCard:checked {
  background: {accent_soft};
  border-color: {accent};
}
QLabel#paneKicker {
  font-size: 11px;
  font-weight: 700;
  letter-spacing: 0.04em;
  text-transform: uppercase;
  color: {muted};
}
QLabel#fieldLabel {
  font-size: 11px;
  font-weight: 700;
  letter-spacing: 0.04em;
  text-transform: uppercase;
  color: {muted};
}
QLabel#hintLabel {
  color: {muted};
  font-size: 12px;
}
QFrame#choiceCard {
  background: {surface};
  border: 1px solid {line};
  border-radius: 10px;
}
QFrame#choiceCard:hover {
  border-color: {accent_border};
}
QFrame#choiceCard[selected="true"] {
  background: {accent_soft};
  border-color: {accent};
}
QFrame#scoreBarTrack {
  background: {score_track};
  border-radius: 999px;
  min-height: 6px;
  max-height: 6px;
}
QFrame#scoreBarFill {
  background: {accent};
  border-radius: 999px;
  min-height: 6px;
  max-height: 6px;
}
QLabel#rankBadge {
  background: {accent_soft};
  color: {accent};
  border-radius: 8px;
  font-weight: 700;
  min-width: 28px;
  max-width: 28px;
  min-height: 28px;
  max-height: 28px;
  qproperty-alignment: AlignCenter;
}
QFrame#compareCol {
  background: {paper};
  border: 1px solid {line};
  border-radius: 12px;
}
QLabel#deltaUp { color: {accent}; font-weight: 650; font-size: 12px; }
QLabel#deltaDown { color: {danger}; font-weight: 650; font-size: 12px; }
QLabel#deltaSame { color: {muted}; font-weight: 650; font-size: 12px; }
QLabel#noteBox {
  background: {note_bg};
  border: 1px solid {note_border};
  border-radius: 10px;
  color: {note_ink};
  font-size: 13px;
  padding: 10px 12px;
}
QPushButton#primaryButton {
  background: {accent};
  color: {on_accent};
  border: 1px solid {accent};
  border-radius: 8px;
  padding: 7px 12px;
  font-weight: 650;
}
QPushButton#primaryButton:hover {
  background: {accent_hover};
}
QPushButton#primaryButton:pressed {
  background: {accent_pressed};
}
QPushButton#subTab {
  background: transparent;
  border: none;
  border-bottom: 2px solid transparent;
  color: {muted};
  font-weight: 650;
  padding: 8px 12px 10px;
}
QPushButton#subTab:checked {
  color: {accent};
  border-bottom-color: {accent};
}
QWidget#altListPane {
  background: {surface};
}
QLabel#altListTitle {
  font-size: 16px;
  font-weight: 700;
  color: {ink};
}
QFrame#altCard {
  background: {paper};
  border: 1px solid {line};
  border-radius: 10px;
}
QFrame#altCard[selected="true"] {
  background: {accent_soft};
  border-color: {accent};
}
QFrame#altCard[dragOver="true"] {
  border-top: 2px solid {accent};
}
QLabel#altGrip {
  color: {grip};
  font-size: 11px;
  font-weight: 700;
  letter-spacing: -1px;
  min-width: 14px;
  max-width: 14px;
}
QFrame#altSwatch {
  background: {alts};
  border-radius: 8px;
}
QFrame#vpSwatch {
  background: {benefits};
  border-radius: 8px;
}
QLabel#altCardName {
  font-size: 15px;
  font-weight: 700;
  color: {ink};
}
QLabel#altCardMeta {
  color: {muted};
  font-size: 13px;
}
QLabel#altClip {
  background: {surface};
  border: 1px solid {line};
  border-radius: 999px;
  color: {muted};
  font-size: 11px;
}
QFrame#altCard[selected="true"] QLabel#altClip {
  border-color: {accent_border};
  color: {accent};
}
QFrame#fileRow {
  background: {surface};
  border: 1px solid {line};
  border-radius: 10px;
}
QPushButton#ghostButton {
  background: transparent;
  border: 1px dashed {line_dashed};
  border-radius: 8px;
  color: {muted};
  padding: 7px 12px;
  font-weight: 650;
}
QPushButton#ghostButton:hover {
  border-color: {accent};
  color: {accent};
}
QToolButton#linkButton {
  background: transparent;
  border: none;
  color: {muted};
  font-weight: 650;
  padding: 4px 6px;
}
QToolButton#linkButton:hover {
  color: {danger};
}
QSplitter#altSplitter::handle {
  background: {line};
  width: 6px;
}
QSplitter#altSplitter::handle:hover {
  background: {accent};
}
QLabel#statusChipWarn {
  background: {warn_chip_bg};
  color: {warn_chip_ink};
  border: 1px solid {warn_chip_border};
  border-radius: 999px;
  padding: 2px 8px;
  font-size: 11px;
  font-weight: 650;
}
QLabel#statusChipOk {
  background: {ok_soft};
  color: {accent};
  border: 1px solid {accent_border};
  border-radius: 999px;
  padding: 2px 8px;
  font-size: 11px;
  font-weight: 650;
}
QLabel#statusChipMute {
  background: {chip_mute};
  color: {muted};
  border: 1px solid {line};
  border-radius: 999px;
  padding: 2px 8px;
  font-size: 11px;
  font-weight: 650;
}
QLabel#statusChipLock {
  background: {lock_bg};
  color: {lock_ink};
  border: 1px solid {lock_border};
  border-radius: 999px;
  padding: 2px 8px;
  font-size: 11px;
  font-weight: 650;
}
QFrame#reportBanner {
  background: {warn_chip_bg};
  border: 1px solid {warn_chip_border};
  border-radius: 10px;
  padding: 10px 12px;
}
QFrame#reportBannerOk {
  background: {ok_soft};
  border: 1px solid {accent_border};
  border-radius: 10px;
  padding: 10px 12px;
}
QFrame#reportListCard {
  background: transparent;
  border: 1px solid transparent;
  border-radius: 10px;
}
QFrame#reportListCard:hover {
  background: {chip_mute};
}
QFrame#reportListCard[selected="true"] {
  background: {accent_soft};
  border-color: {accent_border};
}
QLabel#reportListName {
  font-size: 13px;
  font-weight: 650;
  color: {ink};
}
QFrame#reportFileCard {
  background: {surface};
  border: 1px solid {line};
  border-radius: 10px;
}
QFrame#reportFileCard:hover {
  background: {file_hover};
}
QFrame#reportFileCard[selected="true"] {
  background: {accent_soft};
  border-color: {likert_checked_border};
}
QLabel#reportFileName {
  font-size: 13px;
  font-weight: 650;
  color: {ink};
}
QLabel#reportFileMeta {
  color: {muted};
  font-size: 12px;
}
QLabel#priorityChip {
  background: {accent_soft};
  color: {accent};
  border-radius: 8px;
  padding: 2px 8px;
  font-weight: 650;
}
QFrame#synthDivider {
  color: {line};
  background: {line};
  max-height: 1px;
  border: none;
}
QLabel#ordinalChip {
  background: {accent_soft};
  color: {accent};
  border-radius: 8px;
  padding: 2px 8px;
  font-weight: 650;
}
QWidget#railButton {
  background: transparent;
}
QLabel#railButtonLabel {
  color: {rail_ink};
}
QWidget#railButton[selected="true"] QLabel#railButtonLabel {
  color: {rail_ink_active};
}
"""


def stylesheet_for(tokens: dict[str, str]) -> str:
    # Avoid str.format: QSS rule braces would be treated as fields.
    out = _STYLESHEET_TEMPLATE
    for key, value in tokens.items():
        out = out.replace("{" + key + "}", value)
    return out


# Back-compat for imports that still expect a ready string (light theme).
APP_STYLESHEET = stylesheet_for(LIGHT)
