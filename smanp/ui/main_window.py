from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QAction, QKeySequence, QPixmap
from PySide6.QtWidgets import (
    QApplication,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMenuBar,
    QMessageBox,
    QSizePolicy,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from smanp import __version__
from smanp.branding import ORGANIZATION_NAME, PRODUCT_NAME, PRODUCT_TAGLINE
from smanp.library import DecisionAPI
from smanp.resources import APP_ICON_PATH
from smanp.ui.analysis_panel import AnalysisPanel
from smanp.ui.configuration_panel import ConfigurationPanel
from smanp.ui.data_panel import DataPanel
from smanp.ui.icons import brand_pixmap, rail_pixmap
from smanp.ui.ipc_bridge import IpcBridge
from smanp.ui.preferences import AppPreferences, apply_appearance
from smanp.ui.rail_button import RailButton
from smanp.ui.reports_panel import ReportsPanel
from smanp.ui.setup_panel import SetupPanel
from smanp.ui.structure_canvas import StructureCanvas
from smanp.ui.styles import APP_STYLESHEET
from smanp.ui.synthesis_panel import SynthesisPanel

STAGES = [
    ("setup", "Setup"),
    ("structure", "Structure"),
    ("data", "Data"),
    ("synthesis", "Synthesis"),
    ("analysis", "Analysis"),
    ("reports", "Reports"),
]

STAGE_TITLES = {key: label for key, label in STAGES}
STAGE_TITLES["config"] = "Configuration"

APP_TITLE = PRODUCT_NAME


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self._prefs = AppPreferences()
        self.api = DecisionAPI()
        self._new_decision()
        self._dirty = False
        self._place = "setup"
        self._ipc = IpcBridge(self, self.api)
        self.setWindowTitle(APP_TITLE)
        self.resize(1280, 800)
        self.setStyleSheet(APP_STYLESHEET)

        self._build_menu()
        self._build_body()
        self._sync_identity()
        self._set_dirty(False)
        self.show_stage("setup")

    def _new_decision(self, name: str = "Untitled") -> None:
        defaults = self._prefs.new_model_defaults()
        self.api.new(
            name,
            prefer=float(defaults["prefer"]),
            strongly_prefer=float(defaults["strongly_prefer"]),
            subnetwork_mode=str(defaults["subnetwork_mode"]),
        )

    def _build_menu(self) -> None:
        row = QWidget()
        row.setObjectName("menuBarRow")
        row.setFixedHeight(32)
        lay = QHBoxLayout(row)
        lay.setContentsMargins(0, 0, 12, 0)
        lay.setSpacing(0)

        # A styled QMenuBar paints over setCornerWidget, so the model name
        # sits in this row beside the menu instead of in the corner.
        self._menu_bar = QMenuBar(row)
        self._menu_bar.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Preferred)
        lay.addWidget(self._menu_bar)
        lay.addStretch(1)

        file_menu = self._menu_bar.addMenu("&File")
        act_new = QAction("New", self)
        act_new.triggered.connect(self._new)
        file_menu.addAction(act_new)
        act_open = QAction("Open…", self)
        act_open.triggered.connect(self._open)
        file_menu.addAction(act_open)

        self.recents_menu = file_menu.addMenu("Open &Recent")
        self.recents_menu.setToolTipsVisible(True)
        self.recents_menu.aboutToShow.connect(self._rebuild_recents_menu)

        act_import_sd = QAction("Import SuperDecisions Model…", self)
        act_import_sd.triggered.connect(self._import_sdmod)
        file_menu.addAction(act_import_sd)

        act_save = QAction("&Save", self)
        act_save.setShortcut(QKeySequence.StandardKey.Save)
        act_save.triggered.connect(self._save)
        file_menu.addAction(act_save)
        act_save_as = QAction("Save as…", self)
        act_save_as.setShortcut(QKeySequence.StandardKey.SaveAs)
        act_save_as.triggered.connect(self._save_as)
        file_menu.addAction(act_save_as)

        file_menu.addSeparator()
        act_quit = QAction("&Quit", self)
        quit_seq = QKeySequence(QKeySequence.StandardKey.Quit)
        act_quit.setShortcut(quit_seq if not quit_seq.isEmpty() else QKeySequence("Ctrl+Q"))
        act_quit.setMenuRole(QAction.MenuRole.QuitRole)
        act_quit.triggered.connect(self._quit)
        file_menu.addAction(act_quit)

        edit_menu = self._menu_bar.addMenu("&Edit")
        for standard, label in (
            (QKeySequence.StandardKey.Cut, "Cu&t"),
            (QKeySequence.StandardKey.Copy, "&Copy"),
            (QKeySequence.StandardKey.Paste, "&Paste"),
            (QKeySequence.StandardKey.SelectAll, "Select &All"),
        ):
            act = QAction(label, self)
            act.setShortcut(QKeySequence(standard))
            act.triggered.connect(lambda _=False, s=standard: self._edit_standard(s))
            edit_menu.addAction(act)
        edit_menu.addSeparator()
        act_prefs = QAction("&Preferences…", self)
        act_prefs.setShortcut(QKeySequence(QKeySequence.StandardKey.Preferences))
        act_prefs.setMenuRole(QAction.MenuRole.PreferencesRole)
        act_prefs.triggered.connect(self._show_config)
        edit_menu.addAction(act_prefs)

        self._stage_menu = self._menu_bar.addMenu("Setup")

        view_menu = self._menu_bar.addMenu("&View")
        for key, label in STAGES:
            act = QAction(label, self)
            act.triggered.connect(lambda _=False, k=key: self.show_stage(k))
            view_menu.addAction(act)
        view_menu.addSeparator()
        act_view_config = QAction("Configuration", self)
        act_view_config.triggered.connect(self._show_config)
        view_menu.addAction(act_view_config)

        help_menu = self._menu_bar.addMenu("&Help")
        act_about = QAction(f"About {PRODUCT_NAME}", self)
        act_about.setMenuRole(QAction.MenuRole.AboutRole)
        act_about.triggered.connect(self._about)
        help_menu.addAction(act_about)

        self._build_doc_slot(lay)
        self.setMenuWidget(row)

    def _edit_standard(self, standard: QKeySequence.StandardKey) -> None:
        widget = QApplication.focusWidget()
        if widget is None:
            return
        mapping = {
            QKeySequence.StandardKey.Cut: "cut",
            QKeySequence.StandardKey.Copy: "copy",
            QKeySequence.StandardKey.Paste: "paste",
            QKeySequence.StandardKey.SelectAll: "selectAll",
        }
        method = mapping.get(standard)
        if method and hasattr(widget, method):
            getattr(widget, method)()

    def _rebuild_stage_menu(self) -> None:
        place = self._place
        title = STAGE_TITLES.get(place, "Setup")
        self._stage_menu.setTitle(title)
        self._stage_menu.clear()

        if place == "setup":
            for key, label in (
                ("context", "Context"),
                ("alts", "Alternatives"),
                ("viewpoints", "View Points"),
                ("files", "Attachments"),
            ):
                act = QAction(label, self)
                act.triggered.connect(lambda _=False, k=key: self._goto_setup_sub(k))
                self._stage_menu.addAction(act)
            self._stage_menu.addSeparator()
            self._stage_menu.addAction("Add alternative…", self.setup_panel._add_alt)
            self._stage_menu.addAction("Add view point…", self.setup_panel._add_vp)
            self._stage_menu.addAction("Add attachment…", self.setup_panel._add_file)
        elif place == "structure":
            self._stage_menu.addAction("Add cluster…", self.structure_panel._add_clusters_loop)
            self._stage_menu.addSeparator()
            act_v2 = QAction("Subnetwork mode: v2", self)
            act_v2.setCheckable(True)
            act_v2.setChecked(self.api.decision.subnetwork_mode == "v2")
            act_v2.triggered.connect(lambda: self._set_structure_mode("v2"))
            self._stage_menu.addAction(act_v2)
            act_v1 = QAction("Subnetwork mode: v1", self)
            act_v1.setCheckable(True)
            act_v1.setChecked(self.api.decision.subnetwork_mode == "v1")
            act_v1.triggered.connect(lambda: self._set_structure_mode("v1"))
            self._stage_menu.addAction(act_v1)
        elif place == "data":
            hint = QAction("Enter judgments in the Data panel", self)
            hint.setEnabled(False)
            self._stage_menu.addAction(hint)
        elif place == "synthesis":
            self._stage_menu.addAction(
                "New synthesizer…", self.synthesis_panel._add_synthesizer
            )
        elif place == "analysis":
            self._stage_menu.addAction("New analysis…", self.analysis_panel._add_analysis)
        elif place == "reports":
            self._stage_menu.addAction("New report…", self.reports_panel._new_report)
        elif place == "config":
            self._stage_menu.addAction(
                "New model defaults", self.config_panel.focus_new_models
            )
            self._stage_menu.addAction("Appearance", self.config_panel.focus_appearance)
            self._stage_menu.addSeparator()
            self._stage_menu.addAction(f"About {PRODUCT_NAME}", self._about)

    def _goto_setup_sub(self, key: str) -> None:
        self.show_stage("setup")
        self.setup_panel.show_sub(key)

    def _set_structure_mode(self, mode: str) -> None:
        self.show_stage("structure")
        idx = self.structure_panel.mode_combo.findData(mode)
        if idx >= 0:
            self.structure_panel.mode_combo.setCurrentIndex(idx)

    def _about(self) -> None:
        QMessageBox.about(
            self,
            f"About {PRODUCT_NAME}",
            (
                f"<h3>{PRODUCT_NAME}</h3>"
                f"<p>{PRODUCT_TAGLINE}</p>"
                f"<p>Version {__version__}</p>"
                f"<p>{ORGANIZATION_NAME}</p>"
            ),
        )

    def _build_doc_slot(self, lay: QHBoxLayout) -> None:
        slot = QWidget()
        slot.setObjectName("docSlot")
        slot_lay = QHBoxLayout(slot)
        slot_lay.setContentsMargins(8, 0, 0, 0)
        slot_lay.setSpacing(8)
        mark = QLabel()
        mark.setFixedSize(16, 16)
        mark.setAlignment(Qt.AlignmentFlag.AlignCenter)
        mark_pix = QPixmap(str(APP_ICON_PATH))
        if not mark_pix.isNull():
            screen = self.screen()
            dpr = screen.devicePixelRatio() if screen is not None else 1.0
            side = max(16, int(16 * dpr))
            scaled = mark_pix.scaled(
                side,
                side,
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
            scaled.setDevicePixelRatio(dpr)
            mark.setPixmap(scaled)
        slot_lay.addWidget(mark)
        self.title_label = QLabel(self.api.decision.name)
        self.title_label.setObjectName("appTitle")
        slot_lay.addWidget(self.title_label)
        self.saved_label = QLabel("Saved")
        self.saved_label.setObjectName("appSubtitle")
        slot_lay.addWidget(self.saved_label)
        self._doc_slot = slot
        lay.addWidget(slot)

    def _sync_identity(self) -> None:
        name = self.api.decision.name
        self.title_label.setText(name)
        self.setWindowTitle(f"{name} — {APP_TITLE}")

    def _quit(self) -> None:
        if not self._confirm_discard():
            return
        self._ipc.stop()
        self.close()

    def closeEvent(self, event) -> None:  # noqa: N802 — Qt
        self._ipc.stop()
        super().closeEvent(event)

    def _build_body(self) -> None:
        central = QWidget()
        central.setObjectName("centralRoot")
        self.setCentralWidget(central)
        outer = QVBoxLayout(central)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        body = QHBoxLayout()
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(0)
        outer.addLayout(body, stretch=1)

        rail = QWidget()
        rail.setObjectName("rail")
        rail.setFixedWidth(84)
        rail_lay = QVBoxLayout(rail)
        rail_lay.setContentsMargins(6, 8, 6, 8)
        rail_lay.setSpacing(2)
        self.rail_buttons: dict[str, RailButton] = {}
        for key, label in STAGES:
            btn = RailButton(label, rail_pixmap(key, size=30))
            btn.setCheckable(True)
            btn.setAutoExclusive(True)
            btn.clicked.connect(lambda k=key: self.show_stage(k))
            rail_lay.addWidget(btn)
            self.rail_buttons[key] = btn
        rail_lay.addStretch(1)
        self.config_button = RailButton("Configuration", brand_pixmap(30))
        self.config_button.setCheckable(True)
        self.config_button.clicked.connect(self._show_config)
        rail_lay.addWidget(self.config_button)
        body.addWidget(rail)

        self.stack = QStackedWidget()
        body.addWidget(self.stack, stretch=1)

        self.setup_panel = SetupPanel(self.api)
        self.setup_panel.changed.connect(self._on_changed)
        self.stack.addWidget(self.setup_panel)

        self.structure_panel = StructureCanvas(self.api)
        self.structure_panel.changed.connect(self._on_changed)
        self.structure_panel.network_changed.connect(self._network_changed)
        self.stack.addWidget(self.structure_panel)

        self.data_panel = DataPanel(self.api)
        self.data_panel.changed.connect(self._on_changed)
        self.stack.addWidget(self.data_panel)

        self.synthesis_panel = SynthesisPanel(self.api)
        self.synthesis_panel.changed.connect(self._on_changed)
        self.stack.addWidget(self.synthesis_panel)

        self.analysis_panel = AnalysisPanel(self.api)
        self.analysis_panel.changed.connect(self._on_changed)
        self.stack.addWidget(self.analysis_panel)

        self.reports_panel = ReportsPanel(self.api)
        self.reports_panel.changed.connect(self._on_changed)
        self.stack.addWidget(self.reports_panel)

        self.config_panel = ConfigurationPanel(self._prefs)
        self.stack.addWidget(self.config_panel)

        self._stage_index = {
            "setup": 0,
            "structure": 1,
            "data": 2,
            "synthesis": 3,
            "analysis": 4,
            "reports": 5,
            "config": 6,
        }

    def show_stage(self, key: str) -> None:
        self._place = key
        self.config_button.setChecked(False)
        for k, btn in self.rail_buttons.items():
            selected = k == key
            btn.setChecked(selected)
            btn.setIcon(rail_pixmap(k, color="#ffffff" if selected else "#c9c3b8", size=30))
        self.stack.setCurrentIndex(self._stage_index[key])
        if key == "setup":
            self.setup_panel.refresh()
        elif key == "structure":
            self.structure_panel.refresh()
        elif key == "data":
            # Leaving Structure: drop link selection without rebuilding the hidden canvas.
            self.structure_panel.clear_connection_selection(refresh=False)
            self.data_panel.refresh()
        elif key == "synthesis":
            self.structure_panel.clear_connection_selection(refresh=False)
            self.synthesis_panel.refresh()
        elif key == "analysis":
            self.structure_panel.clear_connection_selection(refresh=False)
            self.analysis_panel.refresh()
        elif key == "reports":
            self.structure_panel.clear_connection_selection(refresh=False)
            self.reports_panel.refresh()
        self._rebuild_stage_menu()

    def _show_config(self) -> None:
        self._place = "config"
        for k, btn in self.rail_buttons.items():
            btn.setChecked(False)
            btn.setIcon(rail_pixmap(k, color="#c9c3b8", size=30))
        self.config_button.setChecked(True)
        self.config_button.setIcon(brand_pixmap(30))
        self.stack.setCurrentIndex(self._stage_index["config"])
        self.config_panel.refresh()
        self._rebuild_stage_menu()

    def _network_changed(self, network_id: str) -> None:
        self.data_panel.set_network(network_id)

    def _on_changed(self) -> None:
        self._sync_identity()
        self._set_dirty(True)

    def _set_dirty(self, dirty: bool) -> None:
        self._dirty = dirty
        self.saved_label.setText("Unsaved" if dirty else "Saved")

    def _recent_paths(self) -> list[str]:
        return self._prefs.recent_paths()

    def _remember_path(self, path: str | Path) -> None:
        self._prefs.remember_path(path)

    def _rebuild_recents_menu(self) -> None:
        self.recents_menu.clear()
        paths = self._recent_paths()
        if not paths:
            empty = QAction("(No recent files)", self)
            empty.setEnabled(False)
            self.recents_menu.addAction(empty)
            return
        for label, tip, path in AppPreferences.recent_menu_entries(paths):
            act = QAction(label, self)
            act.setToolTip(tip)
            act.setStatusTip(tip)
            act.triggered.connect(lambda _=False, p=path: self._open_path(p))
            self.recents_menu.addAction(act)
        self.recents_menu.addSeparator()
        clear = QAction("Clear Recent", self)
        clear.triggered.connect(self._clear_recents)
        self.recents_menu.addAction(clear)

    def _clear_recents(self) -> None:
        self._prefs.clear_recents()

    def _load_decision(self, path: str | Path | None = None) -> None:
        """Refresh panels after new/open. Records ``path`` in Recents when given."""
        self.setup_panel.refresh()
        self.structure_panel.set_network(self.api.decision.root.id)
        self.data_panel.set_network(self.api.decision.root.id)
        self.synthesis_panel.refresh()
        self.analysis_panel.refresh()
        self.reports_panel.refresh()
        self._sync_identity()
        self._set_dirty(False)
        if path is not None:
            self._remember_path(path)
        self._ipc.sync_path(str(self.api.path) if self.api.path else None)

    def _new(self) -> None:
        if not self._confirm_discard():
            return
        self._new_decision()
        self._load_decision()
        self.show_stage("setup")

    def _open(self) -> None:
        if not self._confirm_discard():
            return
        path, _ = QFileDialog.getOpenFileName(
            self, "Open decision", "", f"{PRODUCT_NAME} (*.smanp)"
        )
        if not path:
            return
        self._open_path(path, confirm=False)

    def _import_sdmod(self) -> None:
        if not self._confirm_discard():
            return
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Import SuperDecisions Model",
            "",
            "SuperDecisions (*.sdmod)",
        )
        if not path:
            return
        try:
            warnings = self.api.import_sdmod(path)
        except Exception as exc:
            QMessageBox.critical(self, "Import failed", str(exc))
            return
        # Untitled until Save As .smanp — do not record .sdmod in Recents.
        self._load_decision()
        self._set_dirty(True)
        self.show_stage("structure")
        msg = f"Imported {Path(path).name} (untitled — Save As .smanp)"
        self.statusBar().showMessage(msg, 5000)
        if warnings:
            preview = "\n".join(f"• {w}" for w in warnings[:12])
            extra = "" if len(warnings) <= 12 else f"\n…and {len(warnings) - 12} more"
            QMessageBox.warning(
                self,
                "Import warnings",
                f"Imported with {len(warnings)} warning(s):\n\n{preview}{extra}",
            )

    def _open_path(self, path: str, *, confirm: bool = True) -> None:
        target = Path(path)
        if not target.exists():
            QMessageBox.warning(self, "Missing file", f"File not found:\n{path}")
            self._prefs.remove_recent(path)
            return
        if confirm and not self._confirm_discard():
            return
        try:
            self.api.open(target)
        except Exception as exc:
            QMessageBox.critical(self, "Open failed", str(exc))
            return
        self._load_decision(target)
        self.statusBar().showMessage(f"Opened {target}", 3000)

    def _save(self) -> None:
        if self.api.path is None:
            self._save_as()
            return
        self.api.save()
        self._remember_path(self.api.path)
        self._set_dirty(False)
        self._ipc.sync_path(str(self.api.path))
        self.statusBar().showMessage(f"Saved {self.api.path}", 3000)

    def _save_as(self) -> None:
        path, _ = QFileDialog.getSaveFileName(
            self, "Save decision", "decision.smanp", f"{PRODUCT_NAME} (*.smanp)"
        )
        if not path:
            return
        self.api.save(path)
        self._remember_path(path)
        self._set_dirty(False)
        self._ipc.sync_path(str(self.api.path) if self.api.path else None)
        self.statusBar().showMessage(f"Saved {path}", 3000)

    def _confirm_discard(self) -> bool:
        if not self._dirty:
            return True
        ans = QMessageBox.question(
            self,
            "Unsaved changes",
            "Discard unsaved changes?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        return ans == QMessageBox.StandardButton.Yes
