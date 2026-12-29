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
    QListWidget,
    QListWidgetItem,
    QRadioButton,
    QScrollArea,
    QStackedWidget,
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
from smanp.ui.scroll import install_scroll_gutter
from smanp.ui.widgets import enable_cross_links

# Left-nav categories → stacked page index.
CATEGORIES = (
    ("general", "General"),
    ("new_models", "New models"),
)


class ConfigurationPanel(QWidget):
    """Machine-local preferences (not identity / not the open decision)."""

    preferences_changed = Signal()
    navigated = Signal(str)
    goto_structure = Signal()

    def __init__(self, prefs: AppPreferences | None = None, parent=None) -> None:
        super().__init__(parent)
        self.prefs = prefs or AppPreferences()
        self._loading = False
        self._category = CATEGORIES[0][0]

        outer = QHBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        nav_wrap = QWidget()
        nav_wrap.setObjectName("configNav")
        nav_wrap.setFixedWidth(200)
        nav_lay = QVBoxLayout(nav_wrap)
        nav_lay.setContentsMargins(12, 18, 12, 18)
        nav_lay.setSpacing(8)
        nav_title = QLabel("Configuration")
        nav_title.setObjectName("sheetTitle")
        nav_title.setStyleSheet("font-size: 16px;")
        nav_lay.addWidget(nav_title)

        self.nav = QListWidget()
        self.nav.setObjectName("configNavList")
        self.nav.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        for key, label in CATEGORIES:
            item = QListWidgetItem(label)
            item.setData(Qt.ItemDataRole.UserRole, key)
            self.nav.addItem(item)
        self.nav.currentRowChanged.connect(self._on_nav_changed)
        nav_lay.addWidget(self.nav, stretch=1)
        outer.addWidget(nav_wrap)

        self.stack = QStackedWidget()
        self.stack.setObjectName("configStack")
        outer.addWidget(self.stack, stretch=1)

        self.stack.addWidget(self._page_scroll(self._build_general_page()))
        self.stack.addWidget(self._page_scroll(self._build_new_models_page()))

        self.nav.setCurrentRow(0)
        self.refresh()

    @staticmethod
    def _page_scroll(page: QWidget) -> QScrollArea:
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        scroll.setWidget(page)
        install_scroll_gutter(scroll)
        return scroll

    def _build_general_page(self) -> QWidget:
        page = QWidget()
        page.setObjectName("configGeneral")
        lay = QVBoxLayout(page)
        lay.setContentsMargins(28, 22, 28, 24)
        lay.setSpacing(14)

        about = QWidget()
        about_lay = QHBoxLayout(about)
        about_lay.setContentsMargins(0, 0, 0, 0)
        about_lay.setSpacing(14)
        mark = QLabel()
        mark.setFixedSize(56, 56)
        pix = QPixmap(str(APP_ICON_PATH))
        if not pix.isNull():
            mark.setPixmap(
                pix.scaled(
                    56,
                    56,
                    Qt.AspectRatioMode.KeepAspectRatio,
                    Qt.TransformationMode.SmoothTransformation,
                )
            )
        about_lay.addWidget(mark, alignment=Qt.AlignmentFlag.AlignTop)
        about_text = QVBoxLayout()
        about_text.setSpacing(2)
        title = QLabel(PRODUCT_NAME)
        title.setObjectName("sheetTitle")
        title.setStyleSheet("font-size: 18px;")
        about_text.addWidget(title)
        tag = QLabel(PRODUCT_TAGLINE)
        tag.setObjectName("sheetLead")
        about_text.addWidget(tag)
        meta = QLabel(f"Version {__version__} · {ORGANIZATION_NAME}")
        meta.setObjectName("sheetLead")
        about_text.addWidget(meta)
        about_lay.addLayout(about_text, stretch=1)
        lay.addWidget(about)

        appear_lab = QLabel("Appearance")
        appear_lab.setStyleSheet("font-weight: 650;")
        lay.addWidget(appear_lab)
        self.appear_light = QRadioButton("Light")
        self.appear_dark = QRadioButton("Dark")
        self.appear_system = QRadioButton("System")
        self._appear_group = QButtonGroup(self)
        for btn in (self.appear_light, self.appear_dark, self.appear_system):
            self._appear_group.addButton(btn)
            lay.addWidget(btn)
        self.appear_light.toggled.connect(self._on_appearance_toggled)
        self.appear_dark.toggled.connect(self._on_appearance_toggled)
        self.appear_system.toggled.connect(self._on_appearance_toggled)

        lay.addStretch(1)
        return page

    def _build_new_models_page(self) -> QWidget:
        page = QWidget()
        page.setObjectName("configNewModels")
        lay = QVBoxLayout(page)
        lay.setContentsMargins(28, 22, 28, 24)
        lay.setSpacing(12)

        heading = QLabel("New models")
        heading.setObjectName("sheetTitle")
        lay.addWidget(heading)
        lead = QLabel(
            "These defaults apply when you create a new decision (File → New). "
            "They do not change the model you have open."
        )
        lead.setObjectName("sheetLead")
        lead.setWordWrap(True)
        lay.addWidget(lead)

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
        lay.addLayout(form)

        mode_lab = QLabel("Default subnetwork style")
        mode_lab.setStyleSheet("font-weight: 650;")
        lay.addWidget(mode_lab)
        self.mode_v2 = QRadioButton(
            "v2 — subnetworks on node → cluster connections (recommended)"
        )
        self.mode_v1 = QRadioButton(
            "v1 — subnetworks on host nodes (classic / SuperDecisions-compatible)"
        )
        self._mode_group = QButtonGroup(self)
        self._mode_group.addButton(self.mode_v2)
        self._mode_group.addButton(self.mode_v1)
        self.mode_v2.toggled.connect(self._on_mode_toggled)
        lay.addWidget(self.mode_v2)
        lay.addWidget(self.mode_v1)
        mode_help = QLabel(
            "v2 attaches a child network to a connection (split circle on the link). "
            "v1 attaches a child network under a host node; alternatives for synthesis "
            "live in leaf subnets. Applies to new models only — change the open decision "
            'from <a href="#structure">Structure</a>.'
        )
        mode_help.setObjectName("sheetLead")
        mode_help.setWordWrap(True)
        enable_cross_links(mode_help, lambda _href: self.goto_structure.emit())
        lay.addWidget(mode_help)
        lay.addStretch(1)
        return page

    def current_category(self) -> str:
        return self._category

    def show_category(self, key: str) -> None:
        for i, (cat_key, _label) in enumerate(CATEGORIES):
            if cat_key == key:
                self.nav.setCurrentRow(i)
                return

    def _on_nav_changed(self, row: int) -> None:
        if row < 0:
            return
        key = CATEGORIES[row][0]
        if key != self._category:
            self.navigated.emit(key)
            self._category = key
        self.stack.setCurrentIndex(row)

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
