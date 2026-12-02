"""App Configuration: defaults for new models and appearance."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (
    QButtonGroup,
    QDoubleSpinBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QRadioButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from smanp import __version__
from smanp.branding import ORGANIZATION_NAME, PRODUCT_NAME, PRODUCT_TAGLINE
from smanp.resources import APP_ICON_PATH
from smanp.ui.preferences import (
    AppearanceMode,
    AppPreferences,
    SubnetworkMode,
    apply_appearance,
)


class ConfigurationPanel(QWidget):
    """Machine-local preferences (not identity / not the open decision)."""

    preferences_changed = Signal()

    def __init__(self, prefs: AppPreferences | None = None, parent=None) -> None:
        super().__init__(parent)
        self.prefs = prefs or AppPreferences()
        self._loading = False

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        root = QWidget()
        scroll.setWidget(root)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(scroll)

        lay = QVBoxLayout(root)
        lay.setContentsMargins(24, 22, 24, 24)
        lay.setSpacing(18)

        # --- About strip ---
        about = QWidget()
        about.setObjectName("configAbout")
        about_lay = QHBoxLayout(about)
        about_lay.setContentsMargins(0, 0, 0, 0)
        about_lay.setSpacing(14)
        mark = QLabel()
        mark.setFixedSize(48, 48)
        pix = QPixmap(str(APP_ICON_PATH))
        if not pix.isNull():
            mark.setPixmap(
                pix.scaled(
                    48,
                    48,
                    Qt.AspectRatioMode.KeepAspectRatio,
                    Qt.TransformationMode.SmoothTransformation,
                )
            )
        about_lay.addWidget(mark, alignment=Qt.AlignmentFlag.AlignTop)
        about_text = QVBoxLayout()
        about_text.setSpacing(2)
        title = QLabel(PRODUCT_NAME)
        title.setObjectName("sheetTitle")
        about_text.addWidget(title)
        tag = QLabel(PRODUCT_TAGLINE)
        tag.setObjectName("sheetLead")
        about_text.addWidget(tag)
        meta = QLabel(f"Version {__version__} · {ORGANIZATION_NAME}")
        meta.setObjectName("sheetLead")
        about_text.addWidget(meta)
        about_lay.addLayout(about_text, stretch=1)
        lay.addWidget(about)

        # --- New models ---
        self._new_models_section = QWidget()
        self._new_models_section.setObjectName("configNewModels")
        nm = QVBoxLayout(self._new_models_section)
        nm.setContentsMargins(0, 0, 0, 0)
        nm.setSpacing(8)
        nm_title = QLabel("New models")
        nm_title.setObjectName("sheetTitle")
        nm_title.setStyleSheet("font-size: 16px;")
        nm.addWidget(nm_title)
        nm_lead = QLabel(
            "These defaults apply when you create a new decision (File → New). "
            "They do not change the model you have open."
        )
        nm_lead.setObjectName("sheetLead")
        nm_lead.setWordWrap(True)
        nm.addWidget(nm_lead)

        form = QFormLayout()
        form.setSpacing(10)
        form.setLabelAlignment(Qt.AlignmentFlag.AlignLeft)
        self.prefer_spin = QDoubleSpinBox()
        self.prefer_spin.setRange(1.0, 9.0)
        self.prefer_spin.setSingleStep(0.5)
        self.prefer_spin.setDecimals(1)
        self.prefer_spin.valueChanged.connect(self._on_prefer_changed)
        form.addRow("Default Prefer (simplified pairwise)", self.prefer_spin)

        self.strongly_spin = QDoubleSpinBox()
        self.strongly_spin.setRange(1.0, 9.0)
        self.strongly_spin.setSingleStep(0.5)
        self.strongly_spin.setDecimals(1)
        self.strongly_spin.valueChanged.connect(self._on_strongly_changed)
        form.addRow("Default Strongly Prefer", self.strongly_spin)
        nm.addLayout(form)

        mode_lab = QLabel("Default subnetwork style")
        mode_lab.setStyleSheet("font-weight: 650;")
        nm.addWidget(mode_lab)
        self.mode_v2 = QRadioButton("v2 — subnetworks on node → cluster connections (recommended)")
        self.mode_v1 = QRadioButton("v1 — subnetworks on host nodes (classic / SuperDecisions-compatible)")
        self._mode_group = QButtonGroup(self)
        self._mode_group.addButton(self.mode_v2)
        self._mode_group.addButton(self.mode_v1)
        self.mode_v2.toggled.connect(self._on_mode_toggled)
        nm.addWidget(self.mode_v2)
        nm.addWidget(self.mode_v1)
        mode_help = QLabel(
            "v2 attaches a child network to a connection (split circle on the link). "
            "v1 attaches a child network under a host node; alternatives for synthesis "
            "live in leaf subnets. Applies to new models only — change the open decision "
            "from Structure."
        )
        mode_help.setObjectName("sheetLead")
        mode_help.setWordWrap(True)
        nm.addWidget(mode_help)
        lay.addWidget(self._new_models_section)

        # --- Appearance ---
        self._appearance_section = QWidget()
        self._appearance_section.setObjectName("configAppearance")
        ap = QVBoxLayout(self._appearance_section)
        ap.setContentsMargins(0, 0, 0, 0)
        ap.setSpacing(8)
        ap_title = QLabel("Appearance")
        ap_title.setObjectName("sheetTitle")
        ap_title.setStyleSheet("font-size: 16px;")
        ap.addWidget(ap_title)
        ap_lead = QLabel(
            "Light, Dark, or follow the system. Custom chrome still uses the light "
            "stylesheet until a full dark theme pass; Qt Fusion handles native widgets."
        )
        ap_lead.setObjectName("sheetLead")
        ap_lead.setWordWrap(True)
        ap.addWidget(ap_lead)

        self.appear_light = QRadioButton("Light")
        self.appear_dark = QRadioButton("Dark")
        self.appear_system = QRadioButton("System")
        self._appear_group = QButtonGroup(self)
        for btn in (self.appear_light, self.appear_dark, self.appear_system):
            self._appear_group.addButton(btn)
            ap.addWidget(btn)
        self.appear_light.toggled.connect(self._on_appearance_toggled)
        self.appear_dark.toggled.connect(self._on_appearance_toggled)
        self.appear_system.toggled.connect(self._on_appearance_toggled)
        lay.addWidget(self._appearance_section)

        lay.addStretch(1)
        self.refresh()

    def refresh(self) -> None:
        self._loading = True
        self.prefer_spin.setValue(self.prefs.default_prefer())
        self.strongly_spin.setValue(self.prefs.default_strongly_prefer())
        if self.prefs.default_subnetwork_mode() == "v1":
            self.mode_v1.setChecked(True)
        else:
            self.mode_v2.setChecked(True)
        appearance = self.prefs.appearance()
        if appearance == "light":
            self.appear_light.setChecked(True)
        elif appearance == "dark":
            self.appear_dark.setChecked(True)
        else:
            self.appear_system.setChecked(True)
        self._loading = False

    def focus_new_models(self) -> None:
        self._new_models_section.setFocus(Qt.FocusReason.OtherFocusReason)
        self.prefer_spin.setFocus(Qt.FocusReason.OtherFocusReason)

    def focus_appearance(self) -> None:
        self._appearance_section.setFocus(Qt.FocusReason.OtherFocusReason)
        self.appear_system.setFocus(Qt.FocusReason.OtherFocusReason)

    def _on_prefer_changed(self, value: float) -> None:
        if self._loading:
            return
        self.prefs.set_default_prefer(value)
        self.preferences_changed.emit()

    def _on_strongly_changed(self, value: float) -> None:
        if self._loading:
            return
        self.prefs.set_default_strongly_prefer(value)
        self.preferences_changed.emit()

    def _on_mode_toggled(self, checked: bool) -> None:
        if self._loading or not checked:
            return
        mode: SubnetworkMode = "v1" if self.mode_v1.isChecked() else "v2"
        self.prefs.set_default_subnetwork_mode(mode)
        self.preferences_changed.emit()

    def _on_appearance_toggled(self, checked: bool) -> None:
        if self._loading or not checked:
            return
        mode: AppearanceMode
        if self.appear_light.isChecked():
            mode = "light"
        elif self.appear_dark.isChecked():
            mode = "dark"
        else:
            mode = "system"
        self.prefs.set_appearance(mode)
        apply_appearance(mode)
        self.preferences_changed.emit()
