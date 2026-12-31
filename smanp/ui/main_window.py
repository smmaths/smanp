from __future__ import annotations

from smanp.storage.gate import GateError

from dataclasses import dataclass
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
from smanp.ui.preferences import AppPreferences
from smanp.ui.rail_button import RailButton
from smanp.ui.reports_panel import ReportsPanel
from smanp.ui.setup_panel import SetupPanel
from smanp.ui.structure_canvas import StructureCanvas
from smanp.ui.theme import add_theme_listener, current_tokens, remove_theme_listener
from smanp.ui.synthesis_panel import SynthesisPanel

STAGES = [
    ("setup", "Setup"),
    ("structure", "Structure"),
    ("data", "Data"),
    ("synthesis", "Synthesis"),
    ("analysis", "Analysis"),
    ("reports", "Reports"),
]

STAGE_LABELS = {key: label for key, label in STAGES}
STAGE_LABELS["config"] = "Configuration"

SUB_LABELS = {
    "context": "Context",
    "alts": "Alternatives",
    "viewpoints": "View Points",
    "files": "Attachments",
    "synthesizers": "Synthesizers",
    "compare": "Compare",
    "reports": "Reports",
    "templates": "Templates",
    "general": "General",
    "new_models": "New models",
}

NAV_HISTORY_CAP = 50

APP_TITLE = PRODUCT_NAME


@dataclass(frozen=True)
class Place:
    stage: str
    sub: str | None = None


def place_label(place: Place) -> str:
    stage = STAGE_LABELS.get(place.stage, place.stage)
    if place.sub:
        return f"{stage} / {SUB_LABELS.get(place.sub, place.sub)}"
    return stage


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self._prefs = AppPreferences()
        from smanp.ui.approval import review_code

        self.api = DecisionAPI()
        self.api.review = lambda items: review_code(self, items)
        self._new_decision()
        self._dirty = False
        self._ipc = IpcBridge(self, self.api)
        self._nav_back: list[Place] = []
        self._nav_forward: list[Place] = []
        self._applying = False
        self.setWindowTitle(APP_TITLE)
        self.resize(1280, 800)
        # Chrome stylesheet lives on QApplication (see apply_appearance).

        self._build_menu()
        self._build_body()
        self._sync_identity()
        self._set_dirty(False)
        add_theme_listener(self._on_theme_changed)
        self.show_stage("setup", record=False)
        self._update_nav_actions()

    def _on_theme_changed(self) -> None:
        """Retint the rail and redraw Structure; panels pick up QSS from the app."""
        self._retint_rail()
        self.structure_panel.refresh()

    def _retint_rail(self) -> None:
        tokens = current_tokens()
        current = self.stack.currentWidget()
        if current is self.config_panel:
            idle = tokens["rail_ink"]
            for key, btn in self.rail_buttons.items():
                btn.setChecked(False)
                btn.setIcon(rail_pixmap(key, color=idle, size=30))
            self.config_button.setChecked(True)
            self.config_button.setIcon(brand_pixmap(30))
            return
        active_key = None
        for key, index in self._stage_index.items():
            if key != "config" and self.stack.widget(index) is current:
                active_key = key
                break
        self.config_button.setChecked(False)
        for key, btn in self.rail_buttons.items():
            selected = key == active_key
            btn.setChecked(selected)
            tint = tokens["rail_ink_active"] if selected else tokens["rail_ink"]
            btn.setIcon(rail_pixmap(key, color=tint, size=30))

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

        self.act_back = QAction("Back", self)
        back_seq = QKeySequence(QKeySequence.StandardKey.Back)
        self.act_back.setShortcut(back_seq if not back_seq.isEmpty() else QKeySequence("Alt+Left"))
        self.act_back.setShortcutContext(Qt.ShortcutContext.ApplicationShortcut)
        self.act_back.triggered.connect(self._nav_go_back)
        self.act_forward = QAction("Forward", self)
        forward_seq = QKeySequence(QKeySequence.StandardKey.Forward)
        self.act_forward.setShortcut(
            forward_seq if not forward_seq.isEmpty() else QKeySequence("Alt+Right")
        )
        self.act_forward.setShortcutContext(Qt.ShortcutContext.ApplicationShortcut)
        self.act_forward.triggered.connect(self._nav_go_forward)

        file_menu = self._menu_bar.addMenu("&File")
        act_new = QAction("New", self)
        act_new.triggered.connect(self._new)
        file_menu.addAction(act_new)
        act_open = QAction("Open…", self)
        act_open.triggered.connect(self._open)
        file_menu.addAction(act_open)
        export_review = file_menu.addAction("Review Decision Code with an AI Agent…")
        export_review.triggered.connect(self._review_file)

        self.recents_menu = file_menu.addMenu("Open &Recent")
        self.recents_menu.setToolTipsVisible(True)
        self.recents_menu.aboutToShow.connect(self._rebuild_recents_menu)

        act_import_sd = QAction("Import SuperDecisions Model…", self)
        act_import_sd.triggered.connect(self._import_sdmod)
        file_menu.addAction(act_import_sd)
        self.export_survey = file_menu.addAction("Export Survey…")
        self.export_survey.triggered.connect(self._export_survey)
        self.import_survey = file_menu.addAction("Import Survey Responses…")
        self.import_survey.triggered.connect(self._import_survey)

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
        # StandardKey.Preferences is often empty on Linux; Ctrl+, maps to Cmd+, on macOS.
        prefs_shortcuts = [QKeySequence("Ctrl+,")]
        std_prefs = QKeySequence(QKeySequence.StandardKey.Preferences)
        if not std_prefs.isEmpty() and std_prefs not in prefs_shortcuts:
            prefs_shortcuts.append(std_prefs)
        act_prefs.setShortcuts(prefs_shortcuts)
        act_prefs.setShortcutContext(Qt.ShortcutContext.ApplicationShortcut)
        act_prefs.setMenuRole(QAction.MenuRole.PreferencesRole)
        act_prefs.triggered.connect(self._show_config)
        edit_menu.addAction(act_prefs)
        self._prefs_action = act_prefs

        view_menu = self._menu_bar.addMenu("&View")
        view_menu.addAction(self.act_back)
        view_menu.addAction(self.act_forward)
        view_menu.addSeparator()
        for key, label in STAGES:
            act = QAction(label, self)
            act.triggered.connect(lambda _=False, k=key: self.show_stage(k))
            view_menu.addAction(act)
        setup_subs = view_menu.addMenu("Setup substeps")
        for key, label in (
            ("context", "Context"),
            ("alts", "Alternatives"),
            ("viewpoints", "View Points"),
            ("files", "Attachments"),
        ):
            act = QAction(label, self)
            act.triggered.connect(lambda _=False, k=key: self._goto_setup_sub(k))
            setup_subs.addAction(act)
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

    def _goto_place(self, place: Place) -> None:
        current = self.current_place()
        if place != current:
            self._push_back(current)
        self._apply_place(place)

    def _goto_setup_sub(self, key: str) -> None:
        self._goto_place(Place("setup", key))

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
        remove_theme_listener(self._on_theme_changed)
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
        self.setup_panel.navigated.connect(
            lambda _key: self._on_sub_navigated("setup")
        )
        self.stack.addWidget(self.setup_panel)

        self.structure_panel = StructureCanvas(self.api)
        self.structure_panel.changed.connect(self._on_changed)
        self.structure_panel.network_changed.connect(self._network_changed)
        self.structure_panel.goto_setup_alts.connect(lambda: self._goto_setup_sub("alts"))
        self.stack.addWidget(self.structure_panel)

        self.data_panel = DataPanel(self.api)
        self.data_panel.survey_menu.addActions([self.export_survey, self.import_survey])
        self.data_panel.changed.connect(self._on_changed)
        self.data_panel.goto_setup_viewpoints.connect(
            lambda: self._goto_setup_sub("viewpoints")
        )
        self.stack.addWidget(self.data_panel)

        self.synthesis_panel = SynthesisPanel(self.api)
        self.synthesis_panel.changed.connect(self._on_changed)
        self.synthesis_panel.goto_setup_viewpoints.connect(
            lambda: self._goto_setup_sub("viewpoints")
        )
        self.synthesis_panel.goto_structure.connect(
            lambda: self._goto_place(Place("structure"))
        )
        self.synthesis_panel.navigated.connect(
            lambda _key: self._on_sub_navigated("synthesis")
        )
        self.stack.addWidget(self.synthesis_panel)

        self.analysis_panel = AnalysisPanel(self.api)
        self.analysis_panel.changed.connect(self._on_changed)
        self.analysis_panel.goto_synthesis.connect(
            lambda: self._goto_place(Place("synthesis", "synthesizers"))
        )
        self.stack.addWidget(self.analysis_panel)

        self.reports_panel = ReportsPanel(self.api)
        self.reports_panel.changed.connect(self._on_changed)
        self.reports_panel.navigated.connect(
            lambda _key: self._on_sub_navigated("reports")
        )
        self.stack.addWidget(self.reports_panel)

        self.config_panel = ConfigurationPanel(self._prefs)
        self.config_panel.navigated.connect(
            lambda _key: self._on_sub_navigated("config")
        )
        self.config_panel.goto_structure.connect(
            lambda: self._goto_place(Place("structure"))
        )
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

    def current_place(self) -> Place:
        current = self.stack.currentWidget()
        if current is self.setup_panel:
            return Place("setup", self.setup_panel._sub)
        if current is self.structure_panel:
            return Place("structure")
        if current is self.data_panel:
            return Place("data")
        if current is self.synthesis_panel:
            return Place("synthesis", self.synthesis_panel._sub)
        if current is self.analysis_panel:
            return Place("analysis")
        if current is self.reports_panel:
            return Place("reports", self.reports_panel._tab)
        if current is self.config_panel:
            return Place("config", self.config_panel.current_category())
        return Place("setup", "context")

    def _place_for_stage(self, key: str) -> Place:
        if key == "setup":
            return Place("setup", self.setup_panel._sub)
        if key == "synthesis":
            return Place("synthesis", self.synthesis_panel._sub)
        if key == "reports":
            return Place("reports", self.reports_panel._tab)
        if key == "config":
            return Place("config", self.config_panel.current_category())
        return Place(key)

    def _push_back(self, place: Place) -> None:
        self._nav_back.append(place)
        if len(self._nav_back) > NAV_HISTORY_CAP:
            self._nav_back = self._nav_back[-NAV_HISTORY_CAP:]
        self._nav_forward.clear()
        self._update_nav_actions()

    def _clear_nav_history(self) -> None:
        self._nav_back.clear()
        self._nav_forward.clear()
        self._update_nav_actions()

    def _update_nav_actions(self) -> None:
        can_back = bool(self._nav_back)
        can_forward = bool(self._nav_forward)
        self.act_back.setEnabled(can_back)
        self.act_forward.setEnabled(can_forward)
        if can_back:
            self.act_back.setToolTip(f"Back to {place_label(self._nav_back[-1])}")
        else:
            self.act_back.setToolTip("Back")
        if can_forward:
            self.act_forward.setToolTip(f"Forward to {place_label(self._nav_forward[-1])}")
        else:
            self.act_forward.setToolTip("Forward")

    def _on_sub_navigated(self, stage: str) -> None:
        if self._applying or self.current_place().stage != stage:
            return
        self._push_back(self.current_place())

    def _apply_place(self, place: Place) -> None:
        self._applying = True
        try:
            if place.stage == "config":
                self._show_config(record=False)
                if place.sub:
                    self.config_panel.show_category(place.sub)
            else:
                self.show_stage(place.stage, record=False)
                if place.stage == "setup" and place.sub:
                    self.setup_panel.show_sub(place.sub)
                elif place.stage == "synthesis" and place.sub:
                    self.synthesis_panel.show_sub(place.sub)
                elif place.stage == "reports" and place.sub:
                    self.reports_panel._set_tab(place.sub)
        finally:
            self._applying = False
        self._update_nav_actions()

    def _nav_go_back(self) -> None:
        if not self._nav_back:
            return
        current = self.current_place()
        dest = self._nav_back.pop()
        self._nav_forward.append(current)
        if len(self._nav_forward) > NAV_HISTORY_CAP:
            self._nav_forward = self._nav_forward[-NAV_HISTORY_CAP:]
        self._apply_place(dest)

    def _nav_go_forward(self) -> None:
        if not self._nav_forward:
            return
        current = self.current_place()
        dest = self._nav_forward.pop()
        self._nav_back.append(current)
        if len(self._nav_back) > NAV_HISTORY_CAP:
            self._nav_back = self._nav_back[-NAV_HISTORY_CAP:]
        self._apply_place(dest)

    def show_stage(self, key: str, *, record: bool = True) -> None:
        if record and not self._applying:
            dest = self._place_for_stage(key)
            current = self.current_place()
            if dest != current:
                self._push_back(current)
        self.config_button.setChecked(False)
        for k, btn in self.rail_buttons.items():
            selected = k == key
            btn.setChecked(selected)
            tokens = current_tokens()
            tint = tokens["rail_ink_active"] if selected else tokens["rail_ink"]
            btn.setIcon(rail_pixmap(k, color=tint, size=30))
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
        self._update_nav_actions()

    def _show_config(self, *, record: bool = True) -> None:
        if record and not self._applying:
            dest = Place("config", self.config_panel.current_category())
            current = self.current_place()
            if dest != current:
                self._push_back(current)
        tint = current_tokens()["rail_ink"]
        for k, btn in self.rail_buttons.items():
            btn.setChecked(False)
            btn.setIcon(rail_pixmap(k, color=tint, size=30))
        self.config_button.setChecked(True)
        self.config_button.setIcon(brand_pixmap(30))
        self.stack.setCurrentIndex(self._stage_index["config"])
        self.config_panel.set_decision_path(self.api.path)
        self.config_panel.refresh()
        self._update_nav_actions()

    def _export_survey(self):
        from smanp.ui.survey_dialogs import ExportSurveyDialog

        try:
            ExportSurveyDialog(self.api, self).exec()
        except (ValueError, KeyError) as exc:
            QMessageBox.warning(self, "Cannot export survey", str(exc))

    def _import_survey(self):
        from smanp.ui.survey_dialogs import ImportSurveyDialog

        dialog = ImportSurveyDialog(self.api, self)
        if dialog.exec() and dialog.results:
            first = dialog.results[0]
            self._on_changed()
            self.data_panel.view_point_id = first.view_point_id
            self.data_panel.network_id = next(
                (nid for nid, counts in first.networks.items() if counts["answered"]),
                self.api.decision.root.id,
            )
            self.show_stage("data")
            if first.imported:
                self.data_panel.select_comparison(first.imported[0])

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
        self.show_stage("setup", record=False)
        self._clear_nav_history()

    def _open(self) -> None:
        if not self._confirm_discard():
            return
        path, _ = QFileDialog.getOpenFileName(
            self, "Open decision", "", f"{PRODUCT_NAME} (*.smanp)"
        )
        if not path:
            return
        self._open_path(path, confirm=False)

    def _review_file(self) -> None:
        from smanp.ui.approval import export_dialog

        path, _ = QFileDialog.getOpenFileName(
            self, "Select saved decision for review", "", "SMAnp (*.smanp)"
        )
        if path:
            export_dialog(self, Path(path), self.api.approvals)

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
        self.show_stage("structure", record=False)
        self._clear_nav_history()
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

    def open_path(self, path: str) -> None:
        """Open a ``.smanp`` file at launch (file association or command line)."""
        self._open_path(path, confirm=False)

    def _open_path(self, path: str, *, confirm: bool = True) -> None:
        target = Path(path)
        if not target.exists():
            QMessageBox.warning(self, "Missing file", f"File not found:\n{path}")
            self._prefs.remove_recent(path)
            return
        if confirm and not self._confirm_discard():
            return
        from smanp.ui.approval import export_dialog, review_code

        def review_package(items, snapshot):
            return review_code(
                self, items,
                export=lambda: export_dialog(self, target, self.api.approvals, snapshot),
            )

        try:
            self.api.open(target, review_package=review_package)
        except GateError as exc:
            if exc.payload["code"] == "smanp_update_required":
                QMessageBox.critical(self, "Update SMAnp", str(exc))
            elif exc.payload["code"] != "approval_cancelled":
                QMessageBox.critical(self, "Open failed", str(exc))
            return
        except Exception as exc:
            QMessageBox.critical(self, "Open failed", str(exc))
            return
        self._load_decision(target)
        self._clear_nav_history()
        self.statusBar().showMessage(f"Opened {target}", 3000)

    def _save(self) -> None:
        if self.api.path is None:
            self._save_as()
            return
        try:
            self.api.save()
        except (ValueError, PermissionError) as exc:
            QMessageBox.warning(self, "Save failed", str(exc))
            return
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
        try:
            self.api.save(path)
        except (ValueError, PermissionError) as exc:
            QMessageBox.warning(self, "Save failed", str(exc))
            return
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
