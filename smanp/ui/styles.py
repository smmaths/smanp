APP_STYLESHEET = """
QMainWindow, QWidget#centralRoot {
  background: #f7f6f3;
  color: #1d2430;
  font-family: "Segoe UI", system-ui, sans-serif;
  font-size: 13px;
}
QWidget#rail {
  background: #1d2430;
  color: #c9c3b8;
}
QWidget#subbar {
  background: #ffffff;
  border-bottom: 1px solid #e2ddd4;
}
QPushButton#subPill {
  background: transparent;
  color: #6e675f;
  border: none;
  border-radius: 999px;
  padding: 6px 12px;
}
QPushButton#subPill:checked {
  background: #e4f2ed;
  color: #0e6b56;
  font-weight: 650;
}
QWidget#menuBarRow {
  background: #ffffff;
  border-bottom: 1px solid #e2ddd4;
}
QMenuBar {
  background: transparent;
  padding: 0 4px;
  border: none;
}
QMenuBar::item {
  background: transparent;
  padding: 4px 10px;
  border-radius: 4px;
}
QMenuBar::item:selected {
  background: #f3f1eb;
}
QWidget#docSlot {
  background: transparent;
}
QLabel#appTitle {
  font-size: 13px;
  font-weight: 650;
}
QLabel#appSubtitle {
  color: #6e675f;
  font-size: 12px;
}
QLabel#sheetTitle {
  font-size: 20px;
  font-weight: 650;
}
QLabel#sheetLead {
  color: #6e675f;
  font-size: 13px;
}
QFrame#card, QFrame#qCard {
  background: #ffffff;
  border: 1px solid #e2ddd4;
  border-radius: 12px;
}
QLabel#qHeadLeft, QLabel#qHeadRight {
  font-size: 14px;
  font-weight: 700;
  color: #1d2430;
}
QLabel#qHeadOr {
  color: #6e675f;
  font-size: 12px;
  font-weight: 650;
  text-transform: uppercase;
  letter-spacing: 0.04em;
}
QLabel#qEnds {
  color: #6e675f;
  font-size: 11px;
}
QFrame#likertCell {
  background: #f7f6f3;
  border: 1px solid #e2ddd4;
  border-radius: 10px;
}
QFrame#likertCell:hover {
  border-color: #9fc4b8;
}
QFrame#likertCell[checked="true"] {
  background: #e4f2ed;
  border-color: #8fbfb0;
}
QLabel#likertTitle {
  font-size: 11px;
  font-weight: 700;
  color: #1d2430;
  line-height: 1.25;
}
QFrame#likertCell[checked="true"] QLabel#likertTitle {
  color: #0e6b56;
}
QLabel#likertCaption {
  font-size: 11px;
  font-weight: 500;
  color: #6e675f;
  line-height: 1.25;
}
QFrame#likertCell[checked="true"] QLabel#likertCaption {
  color: #0e6b56;
  font-weight: 650;
}
QFrame#viewToggleWrap {
  border: 1px solid #cfc8bc;
  border-radius: 999px;
  background: #ffffff;
}
QPushButton#modeToggle {
  background: #f3f1eb;
  border: none;
  border-radius: 999px;
  padding: 5px 12px;
  color: #6e675f;
}
QPushButton#modeToggle:checked {
  background: #ffffff;
  color: #1d2430;
  font-weight: 650;
}
QPushButton#pill {
  background: #e4f2ed;
  color: #0e6b56;
  border: 1px solid rgba(14, 107, 86, 0.28);
  border-radius: 999px;
  padding: 6px 12px 6px 14px;
  font-size: 13px;
  font-weight: 650;
  text-align: left;
}
QPushButton#pill:hover {
  background: #d7ebe3;
}
QPushButton#pill:disabled {
  color: #8a847c;
  background: #f0eeea;
  border-color: #e2ddd4;
}
QPushButton#primary {
  background: #0e6b56;
  color: white;
  border: none;
  border-radius: 8px;
  padding: 8px 12px;
}
QToolButton#addButton {
  background: #0e6b56;
  color: white;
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
  background: #0c5c4a;
}
QToolButton#addButton:pressed {
  background: #0a4f40;
}
QLineEdit, QTextEdit, QPlainTextEdit, QComboBox, QSpinBox, QDoubleSpinBox {
  background: #ffffff;
  border: 1px solid #e2ddd4;
  border-radius: 8px;
  padding: 6px 8px;
}
QTableWidget#synthMatrix {
  background: #ffffff;
  border: 1px solid #e2ddd4;
  border-radius: 12px;
  gridline-color: #e2ddd4;
  font-variant-numeric: tabular-nums;
}
QTableWidget#synthMatrix::item {
  padding: 4px 6px;
}
QListWidget, QTableWidget {
  background: #ffffff;
  border: 1px solid #e2ddd4;
  border-radius: 10px;
}
QWidget#configNav {
  background: #f3f1eb;
  border-right: 1px solid #e2ddd4;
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
  color: #1d2430;
}
QListWidget#configNavList::item:selected {
  background: #e4f2ed;
  color: #0e6b56;
  font-weight: 650;
}
QListWidget#configNavList::item:hover:!selected {
  background: #ebe7e0;
}
QWidget#configStack {
  background: #f7f6f3;
}
QStatusBar {
  background: #ffffff;
  color: #6e675f;
}
QFrame#cascadeBar {
  background: #ffffff;
  border-bottom: 1px solid #e2ddd4;
}
QLabel#cascadeLabel {
  font-size: 11px;
  font-weight: 650;
  letter-spacing: 0.04em;
  color: #6e675f;
}
QWidget#judgmentsPane {
  background: #f7f6f3;
  border-right: 1px solid #e2ddd4;
}
QWidget#prioritiesPane {
  background: #ffffff;
}
QPushButton#viewToggle {
  background: transparent;
  border: none;
  border-right: 1px solid #cfc8bc;
  border-radius: 0;
  padding: 6px 14px;
  color: #6e675f;
  font-size: 12px;
  font-weight: 650;
}
QPushButton#viewToggle[last="true"] {
  border-right: none;
}
QPushButton#viewToggle:checked {
  background: #e4f2ed;
  color: #0e6b56;
}
QToolButton#scaleToggle {
  background: #ffffff;
  border: 1px solid #e2ddd4;
  border-radius: 12px;
  padding: 10px 12px;
  font-weight: 700;
  text-align: left;
}
QPushButton#synthCard {
  background: #f7f6f3;
  border: 1px solid #e2ddd4;
  border-radius: 10px;
  padding: 10px 12px;
  text-align: left;
}
QPushButton#synthCard:checked {
  background: #e4f2ed;
  border-color: #0e6b56;
}
QLabel#paneKicker {
  font-size: 11px;
  font-weight: 700;
  letter-spacing: 0.04em;
  text-transform: uppercase;
  color: #6e675f;
}
QLabel#fieldLabel {
  font-size: 11px;
  font-weight: 700;
  letter-spacing: 0.04em;
  text-transform: uppercase;
  color: #6e675f;
}
QLabel#hintLabel {
  color: #6e675f;
  font-size: 12px;
}
QFrame#choiceCard {
  background: #ffffff;
  border: 1px solid #e2ddd4;
  border-radius: 10px;
}
QFrame#choiceCard[selected="true"] {
  background: #e4f2ed;
  border-color: #0e6b56;
}
QFrame#scoreBarTrack {
  background: #ece8e0;
  border-radius: 999px;
  min-height: 6px;
  max-height: 6px;
}
QFrame#scoreBarFill {
  background: #0e6b56;
  border-radius: 999px;
  min-height: 6px;
  max-height: 6px;
}
QLabel#rankBadge {
  background: #e4f2ed;
  color: #0e6b56;
  border-radius: 8px;
  font-weight: 700;
  min-width: 28px;
  max-width: 28px;
  min-height: 28px;
  max-height: 28px;
  qproperty-alignment: AlignCenter;
}
QFrame#compareCol {
  background: #f7f6f3;
  border: 1px solid #e2ddd4;
  border-radius: 12px;
}
QLabel#deltaUp { color: #0e6b56; font-weight: 650; font-size: 12px; }
QLabel#deltaDown { color: #9b2c2c; font-weight: 650; font-size: 12px; }
QLabel#deltaSame { color: #6e675f; font-weight: 650; font-size: 12px; }
QLabel#noteBox {
  background: #fff8e8;
  border: 1px solid #ead9a8;
  border-radius: 10px;
  color: #5c4b1a;
  font-size: 13px;
  padding: 10px 12px;
}
QPushButton#primaryButton {
  background: #0e6b56;
  color: #ffffff;
  border: 1px solid #0e6b56;
  border-radius: 8px;
  padding: 7px 12px;
  font-weight: 650;
}
QPushButton#primaryButton:hover {
  background: #0c5c4a;
}
QPushButton#subTab {
  background: transparent;
  border: none;
  border-bottom: 2px solid transparent;
  color: #6e675f;
  font-weight: 650;
  padding: 8px 12px 10px;
}
QPushButton#subTab:checked {
  color: #0e6b56;
  border-bottom-color: #0e6b56;
}
QWidget#altListPane {
  background: #ffffff;
}
QLabel#altListTitle {
  font-size: 16px;
  font-weight: 700;
  color: #1d2430;
}
QFrame#altCard {
  background: #f7f6f3;
  border: 1px solid #e2ddd4;
  border-radius: 10px;
}
QFrame#altCard[selected="true"] {
  background: #e4f2ed;
  border-color: #0e6b56;
}
QFrame#altCard[dragOver="true"] {
  border-top: 2px solid #0e6b56;
}
QLabel#altGrip {
  color: #b0a89c;
  font-size: 11px;
  font-weight: 700;
  letter-spacing: -1px;
  min-width: 14px;
  max-width: 14px;
}
QFrame#altSwatch {
  background: #e6eef8;
  border-radius: 8px;
}
QFrame#vpSwatch {
  background: #e5f2ea;
  border-radius: 8px;
}
QLabel#altCardName {
  font-size: 15px;
  font-weight: 700;
  color: #1d2430;
}
QLabel#altCardMeta {
  color: #6e675f;
  font-size: 13px;
}
QLabel#altClip {
  background: #ffffff;
  border: 1px solid #e2ddd4;
  border-radius: 999px;
  color: #6e675f;
  font-size: 11px;
}
QFrame#altCard[selected="true"] QLabel#altClip {
  border-color: rgba(14, 107, 86, 0.28);
  color: #0e6b56;
}
QFrame#fileRow {
  background: #ffffff;
  border: 1px solid #e2ddd4;
  border-radius: 10px;
}
QPushButton#ghostButton {
  background: transparent;
  border: 1px dashed #cfc8bc;
  border-radius: 8px;
  color: #6e675f;
  padding: 7px 12px;
  font-weight: 650;
}
QPushButton#ghostButton:hover {
  border-color: #0e6b56;
  color: #0e6b56;
}
QToolButton#linkButton {
  background: transparent;
  border: none;
  color: #6e675f;
  font-weight: 650;
  padding: 4px 6px;
}
QToolButton#linkButton:hover {
  color: #9b2c2c;
}
QSplitter#altSplitter::handle {
  background: #e2ddd4;
  width: 6px;
}
QSplitter#altSplitter::handle:hover {
  background: #0e6b56;
}
QLabel#statusChipWarn {
  background: #f6edd9;
  color: #8a5a12;
  border: 1px solid #e5d5b0;
  border-radius: 999px;
  padding: 2px 8px;
  font-size: 11px;
  font-weight: 650;
}
QLabel#statusChipOk {
  background: #e4f2ed;
  color: #0e6b56;
  border: 1px solid rgba(14, 107, 86, 0.28);
  border-radius: 999px;
  padding: 2px 8px;
  font-size: 11px;
  font-weight: 650;
}
QLabel#statusChipMute {
  background: #eeeae4;
  color: #6e675f;
  border: 1px solid #e2ddd4;
  border-radius: 999px;
  padding: 2px 8px;
  font-size: 11px;
  font-weight: 650;
}
QLabel#statusChipLock {
  background: #eef3f8;
  color: #3d4a5c;
  border: 1px solid #d5dee8;
  border-radius: 999px;
  padding: 2px 8px;
  font-size: 11px;
  font-weight: 650;
}
QFrame#reportBanner {
  background: #f6edd9;
  border: 1px solid #e5d5b0;
  border-radius: 10px;
  padding: 10px 12px;
}
QFrame#reportBannerOk {
  background: #e4f2ed;
  border: 1px solid rgba(14, 107, 86, 0.28);
  border-radius: 10px;
  padding: 10px 12px;
}
QFrame#reportListCard {
  background: transparent;
  border: 1px solid transparent;
  border-radius: 10px;
}
QFrame#reportListCard:hover {
  background: #f0eeea;
}
QFrame#reportListCard[selected="true"] {
  background: #e4f2ed;
  border-color: rgba(14, 107, 86, 0.28);
}
QLabel#reportListName {
  font-size: 13px;
  font-weight: 650;
  color: #1d2430;
}
QFrame#reportFileCard {
  background: #ffffff;
  border: 1px solid #e2ddd4;
  border-radius: 10px;
}
QFrame#reportFileCard:hover {
  background: #fbfaf8;
}
QFrame#reportFileCard[selected="true"] {
  background: #e4f2ed;
  border-color: #8fbfb0;
}
QLabel#reportFileName {
  font-size: 13px;
  font-weight: 650;
  color: #1d2430;
}
QLabel#reportFileMeta {
  color: #6e675f;
  font-size: 12px;
}
"""
