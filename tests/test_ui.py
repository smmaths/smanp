from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

pytest.importorskip("PySide6")

from smanp.ui.main_window import MainWindow


@pytest.fixture
def window(qtbot):
    win = MainWindow()
    qtbot.addWidget(win)
    return win


def test_create_package_and_edit_context(window, qtbot, tmp_path: Path) -> None:
    window.setup_panel.show_sub("context")
    window.setup_panel.context_edit.setPlainText("# Decision\n\nNotes")
    assert window.api.get_context_markdown().startswith("# Decision")
    path = tmp_path / "ui.smanp"
    window.api.save(path)
    assert path.exists()


def test_add_alternative(window, qtbot) -> None:
    window.show_stage("setup")
    window.setup_panel.show_sub("alts")
    window.api.add_alternative("Electric")
    window.setup_panel.refresh()
    # List host keeps a trailing stretch item after the cards.
    assert window.setup_panel.alt_list_host.count() == 2
    assert window.setup_panel._selected_alt_id is not None
    assert not window.setup_panel.alt_detail.isHidden()
    assert window.setup_panel.alt_empty.isHidden()


def test_view_points_list_detail(window, qtbot) -> None:
    window.show_stage("setup")
    window.setup_panel.show_sub("viewpoints")
    # Seeded Default view point is already present.
    assert window.setup_panel.vp_list_host.count() >= 2
    vp = window.api.add_view_point("Operations", "Ops lens")
    window.setup_panel.refresh()
    assert window.setup_panel._selected_vp_id is not None
    assert not window.setup_panel.vp_detail.isHidden()
    window.setup_panel._select_vp(vp.id)
    assert window.setup_panel.vp_name.text() == "Operations"
    window.setup_panel.vp_desc_edit.setPlainText("Updated **markdown**")
    window.setup_panel._flush_vp_fields()
    assert window.api.decision.view_point(vp.id).description.startswith("Updated")


def test_connect_nodes_on_canvas(window, qtbot) -> None:
    api = window.api
    costs = api.add_cluster("Costs", x=40, y=40)
    price = api.add_node(costs.id, "Price")
    alt = api.add_alternative("Electric")
    api.connect(price.id, alt.id)
    window.show_stage("structure")
    window.structure_panel.refresh()
    comps = api.decision.root.list_comparisons()
    assert any(c["kind"] == "node_cluster" for c in comps)


def test_change_method_and_pairwise(window, qtbot) -> None:
    api = window.api
    costs = api.add_cluster("Costs")
    price = api.add_node(costs.id, "Price")
    a = api.add_alternative("Electric")
    b = api.add_alternative("Hybrid")
    api.connect(price.id, a.id)
    api.connect(price.id, b.id)
    key = api.decision.root.list_comparisons()[0]["key"]
    api.set_comparison_method(key, "direct")
    assert api.decision.root.comparison_methods[key] == "direct"
    api.set_comparison_method(key, "pairwise")
    vp = api.decision.view_points[0].id
    api.set_judgment(key, vp, {f"{a.id}|{b.id}": 3})
    result = api.local_priority(key, vp)
    assert result[a.id] > result[b.id]


def test_rail_stage_buttons(window, qtbot) -> None:
    window.show_stage("data")
    assert window.rail_buttons["data"].isChecked()
    window.show_stage("structure")
    assert window.stack.currentWidget() is window.structure_panel


def test_config_rail_and_new_model_prefs(window, qtbot, tmp_path) -> None:
    from PySide6.QtCore import QSettings

    from smanp.ui.preferences import AppPreferences

    settings = QSettings(str(tmp_path / "ui-prefs.ini"), QSettings.Format.IniFormat)
    prefs = AppPreferences(settings)
    prefs.set_default_prefer(4.5)
    prefs.set_default_strongly_prefer(8.5)
    prefs.set_default_subnetwork_mode("v1")
    window._prefs = prefs
    window.config_panel.prefs = prefs
    window.config_panel.refresh()

    window.show_stage("setup")
    window._show_config()
    assert window.config_button.isChecked()
    assert window.stack.currentWidget() is window.config_panel
    assert not window.rail_buttons["setup"].isChecked()

    titles = [a.text().replace("&", "") for a in window._menu_bar.actions()]
    assert titles[:4] == ["File", "Edit", "View", "Help"]
    assert not hasattr(window, "_stage_menu")

    panel = window.config_panel
    assert panel.nav.count() == 3
    panel.show_category("new_models")
    assert panel.stack.currentIndex() == 1
    assert panel.appear_light is not None
    panel.show_category("plugins")
    assert panel.stack.currentIndex() == 2
    assert panel.plugin_installed is not None
    panel.show_category("general")
    assert panel.stack.currentIndex() == 0

    window._new_decision()
    assert window.api.decision.prefer == 4.5
    assert window.api.decision.strongly_prefer == 8.5
    assert window.api.decision.subnetwork_mode == "v1"


def test_edit_menu_has_preferences(window, qtbot) -> None:
    from PySide6.QtGui import QAction, QKeySequence

    found = False
    for action in window._menu_bar.actions():
        menu = action.menu()
        if menu is None or action.text().replace("&", "") != "Edit":
            continue
        for sub in menu.actions():
            if "Preferences" in sub.text().replace("&", ""):
                found = True
                assert sub.menuRole() == QAction.MenuRole.PreferencesRole
                assert QKeySequence("Ctrl+,") in sub.shortcuts()
                break
    assert found
    window.show_stage("data")
    window._prefs_action.trigger()
    assert window.stack.currentWidget() is window.config_panel


def test_synthesis_expand_hides_edit_keeps_list(window, qtbot) -> None:
    api = window.api
    costs = api.add_cluster("Costs")
    price = api.add_node(costs.id, "Price")
    a = api.add_alternative("Electric")
    b = api.add_alternative("Hybrid")
    api.connect(price.id, a.id)
    api.connect(price.id, b.id)
    vp = api.decision.view_points[0].id
    key = api.decision.root.comparison_key_node_cluster(
        price.id, api.decision.root.alternatives_cluster().id
    )
    api.set_judgment(key, vp, {f"{a.id}|{b.id}": 4.0})

    window.resize(1280, 800)
    window.show()
    window.show_stage("synthesis")
    panel = window.synthesis_panel
    panel.refresh()
    qtbot.wait(20)
    assert not panel.list_wrap.isHidden()
    assert not panel.edit_scroll.isHidden()
    assert panel.expand_btn.isEnabled()
    assert not panel._expanded
    from PySide6.QtWidgets import QLabel

    collapsed_titles = [
        lab
        for lab in panel.result_wrap.findChildren(QLabel)
        if lab.isVisible() and lab.text() == "Supermatrices" and lab.objectName() == "sheetTitle"
    ]
    collapsed_notes = [
        lab.text()
        for lab in panel.result_wrap.findChildren(QLabel)
        if lab.isVisible() and "Click Expand to view the unscaled supermatrix" in lab.text()
    ]
    assert collapsed_titles
    assert collapsed_notes
    result_title = panel.result_title
    assert collapsed_titles[0].font().pointSizeF() == result_title.font().pointSizeF()
    assert collapsed_titles[0].font().weight() == result_title.font().weight()

    panel._toggle_expand()
    qtbot.wait(20)
    assert panel._expanded
    assert not panel.list_wrap.isHidden()
    assert panel.edit_scroll.isHidden()
    assert panel.expand_btn.text() == "Collapse"
    assert panel._last_result is not None
    assert panel._last_result.get("networks")

    from PySide6.QtGui import QFont, QFontMetrics
    from PySide6.QtWidgets import QLabel, QPushButton, QTableWidget, QWidget

    scores = panel.result_wrap.findChild(QWidget, "scoreListRoot")
    matrix = panel.result_wrap.findChild(QTableWidget, "synthMatrix")
    assert scores is not None and scores.isVisible()
    assert matrix is not None and matrix.isVisible()
    assert matrix.font().isFeatureSet(QFont.Tag("tnum"))
    score_bottom = scores.mapTo(panel.result_wrap, scores.rect().bottomLeft()).y()
    matrix_top = matrix.mapTo(panel.result_wrap, matrix.rect().topLeft()).y()
    score_left = scores.mapTo(panel.result_wrap, scores.rect().topLeft()).x()
    matrix_left = matrix.mapTo(panel.result_wrap, matrix.rect().topLeft()).x()
    assert matrix_top >= score_bottom
    assert abs(matrix_left - score_left) <= 24
    leftover_hint = [
        lab
        for lab in panel.result_wrap.findChildren(QLabel)
        if lab.isVisible() and lab.text() == "Supermatrices"
    ]
    assert leftover_hint == []
    limit_btn = next(
        btn
        for btn in panel.result_wrap.findChildren(QPushButton)
        if btn.text() == "Limit matrix"
    )
    checked_font = QFont(limit_btn.font())
    checked_font.setWeight(QFont.Weight.DemiBold)
    assert limit_btn.width() >= QFontMetrics(checked_font).horizontalAdvance("Limit matrix") + 24

    from smanp.ui.scroll import SCROLL_EDGE_PAD

    score_labels = [
        lab
        for lab in panel.result_wrap.findChildren(QLabel)
        if lab.property("role") == "score" and lab.isVisible()
    ]
    score_bars = [
        bar
        for bar in panel.result_wrap.findChildren(QWidget)
        if bar.objectName() == "scoreBarTrack" and bar.isVisible()
    ]
    assert score_labels and score_bars
    viewport = panel.result_scroll.viewport()
    for widget in (*score_labels, *score_bars):
        right = widget.mapTo(viewport, widget.rect().topRight()).x()
        assert right <= viewport.width() - SCROLL_EDGE_PAD

    panel.result_scroll.setFixedHeight(220)
    qtbot.wait(20)
    bar = panel.result_scroll.verticalScrollBar()
    assert bar.isVisible()
    bar_left = bar.mapTo(viewport, bar.rect().topLeft()).x()
    for widget in (*score_labels, *score_bars):
        right = widget.mapTo(viewport, widget.rect().topRight()).x()
        assert right <= viewport.width() - SCROLL_EDGE_PAD
        if bar_left > 0:
            assert right < bar_left

    panel._on_escape()
    assert not panel._expanded
    assert not panel.edit_scroll.isHidden()


def test_synthesis_matrix_toggle_uses_cached_matrices(window, qtbot, monkeypatch) -> None:
    api = window.api
    costs = api.add_cluster("Costs")
    price = api.add_node(costs.id, "Price")
    a = api.add_alternative("Electric")
    b = api.add_alternative("Hybrid")
    api.connect(price.id, a.id)
    api.connect(price.id, b.id)
    vp = api.decision.view_points[0].id
    key = api.decision.root.comparison_key_node_cluster(
        price.id, api.decision.root.alternatives_cluster().id
    )
    api.set_judgment(key, vp, {f"{a.id}|{b.id}": 4.0})

    window.resize(1280, 800)
    window.show()
    window.show_stage("synthesis")
    panel = window.synthesis_panel
    panel.refresh()
    qtbot.wait(20)
    assert panel._last_result is not None
    assert panel._last_result.get("networks")
    pack = panel._last_result["networks"][0]
    assert pack.get("limit") and pack.get("scaled") and pack.get("unscaled")

    panel._toggle_expand()
    qtbot.wait(20)
    calls = {"n": 0}
    original = panel.api.synthesize

    def counted(*args, **kwargs):
        calls["n"] += 1
        return original(*args, **kwargs)

    monkeypatch.setattr(panel.api, "synthesize", counted)
    from PySide6.QtWidgets import QPushButton, QTableWidget

    scaled_btn = next(
        btn for btn in panel.result_wrap.findChildren(QPushButton) if btn.text() == "Scaled"
    )
    scaled_btn.click()
    qtbot.wait(20)
    assert calls["n"] == 0
    assert panel._matrix_kind == "scaled"
    table = panel.result_wrap.findChild(QTableWidget, "synthMatrix")
    assert table is not None
    expected = float(pack["scaled"][0][0])
    shown = table.item(0, 0).text()
    if expected == 0.0:
        assert shown == "·"
    else:
        assert shown == f"{expected:.{panel._matrix_digits}f}"


def test_import_sdmod_loads_untitled(window, qtbot) -> None:
    src = Path(__file__).resolve().parents[1] / "examples" / "SuperDecisions" / "Car.sdmod"
    assert src.exists()
    warnings = window.api.import_sdmod(src)
    assert isinstance(warnings, list)
    assert window.api.path is None
    assert window.api.decision.subnetwork_mode == "v1"
    window._load_decision()
    window._set_dirty(True)
    assert len(window.api.decision.root.clusters) == 3
    assert callable(window._import_sdmod)


def test_data_cascade_method_switch_and_judgments(window, qtbot) -> None:
    api = window.api
    costs = api.add_cluster("Costs")
    benefits = api.add_cluster("Benefits")
    price = api.add_node(costs.id, "Price")
    quality = api.add_node(benefits.id, "Quality")
    a = api.add_alternative("Electric")
    b = api.add_alternative("Hybrid")
    api.connect(price.id, a.id)
    api.connect(price.id, b.id)
    api.connect(quality.id, a.id)
    api.connect(quality.id, b.id)

    price_alts = api.decision.root.comparison_key_node_cluster(
        price.id, api.decision.root.alternatives_cluster().id
    )
    quality_alts = api.decision.root.comparison_key_node_cluster(
        quality.id, api.decision.root.alternatives_cluster().id
    )
    api.set_comparison_method(price_alts, "pairwise")
    api.set_comparison_method(quality_alts, "simplified")

    window.show_stage("data")
    panel = window.data_panel
    panel.refresh()

    # Select Price → Alternatives
    src = panel.source_combo.findData(price.id)
    assert src >= 0
    panel.source_combo.setCurrentIndex(src)
    dest = panel.dest_combo.findData(api.decision.root.alternatives_cluster().id)
    assert dest >= 0
    panel.dest_combo.setCurrentIndex(dest)
    assert panel.comparison_key == price_alts
    assert "Pairwise" in panel.method_pill.text()

    # Changing source loads the other comparison's method
    src_q = panel.source_combo.findData(quality.id)
    panel.source_combo.setCurrentIndex(src_q)
    dest = panel.dest_combo.findData(api.decision.root.alternatives_cluster().id)
    panel.dest_combo.setCurrentIndex(dest)
    assert panel.comparison_key == quality_alts
    assert "Simplified" in panel.method_pill.text()

    # Save a simplified Likert judgment through the panel API path
    vp = api.decision.view_points[0].id
    panel.view_point_id = vp
    panel._save_payload({f"{a.id}|{b.id}": -1})
    assert api.decision.root.judgments[quality_alts][vp][f"{a.id}|{b.id}"] == -1

    # Switch back to pairwise path and save a Saaty value
    panel.source_combo.setCurrentIndex(src)
    dest = panel.dest_combo.findData(api.decision.root.alternatives_cluster().id)
    panel.dest_combo.setCurrentIndex(dest)
    panel._save_payload({f"{a.id}|{b.id}": 3.0})
    assert api.decision.root.judgments[price_alts][vp][f"{a.id}|{b.id}"] == 3.0
    assert abs(sum(api.local_priority(price_alts, vp).values()) - 1.0) < 1e-8


def test_synthesis_panel_lists_standard(window, qtbot) -> None:
    api = window.api
    costs = api.add_cluster("Costs")
    price = api.add_node(costs.id, "Price")
    a = api.add_alternative("Electric")
    b = api.add_alternative("Hybrid")
    api.connect(price.id, a.id)
    api.connect(price.id, b.id)
    key = api.decision.root.list_comparisons()[0]["key"]
    vp = api.decision.view_points[0].id
    api.set_judgment(key, vp, {f"{a.id}|{b.id}": 3})
    window.show_stage("synthesis")
    assert window.stack.currentWidget() is window.synthesis_panel
    names = [s.name for s in api.list_synthesizers()]
    assert "Standard" in names
    result = api.synthesize()
    assert result["ranks"][0]["name"] in {"Electric", "Hybrid"}


def test_synthesis_list_cards_fit_left_pane(window, qtbot) -> None:
    from PySide6.QtWidgets import QPushButton

    api = window.api
    costs = api.add_cluster("Costs")
    price = api.add_node(costs.id, "Price")
    a = api.add_alternative("Electric")
    b = api.add_alternative("Hybrid")
    api.connect(price.id, a.id)
    api.connect(price.id, b.id)
    key = api.decision.root.list_comparisons()[0]["key"]
    vp = api.decision.view_points[0].id
    api.set_judgment(key, vp, {f"{a.id}|{b.id}": 3})
    window.resize(1280, 800)
    window.show()
    window.show_stage("synthesis")
    panel = window.synthesis_panel
    qtbot.wait(20)
    cards = [
        btn
        for btn in panel.list_wrap.findChildren(QPushButton)
        if btn.objectName() == "synthCard" and btn.isVisible()
    ]
    assert cards
    pane_right = panel.list_wrap.rect().right()
    for card in cards:
        right = card.mapTo(panel.list_wrap, card.rect().topRight()).x()
        assert right <= pane_right
        assert card.width() < panel.list_wrap.width()


def test_standard_edit_forks_new_synthesizer(window, qtbot, monkeypatch) -> None:
    from PySide6.QtWidgets import QMessageBox

    api = window.api
    costs = api.add_cluster("Costs")
    price = api.add_node(costs.id, "Price")
    a = api.add_alternative("Electric")
    b = api.add_alternative("Hybrid")
    api.connect(price.id, a.id)
    api.connect(price.id, b.id)
    window.show_stage("synthesis")
    panel = window.synthesis_panel
    std = api.decision.standard_synthesizer()
    panel._selected_id = std.id
    panel.refresh()

    monkeypatch.setattr(
        QMessageBox,
        "question",
        lambda *args, **kwargs: QMessageBox.StandardButton.Yes,
    )
    panel.combine_lim.button.click()

    synths = api.list_synthesizers()
    assert len(synths) == 2
    assert std.combine == "average_then_limit"
    forked = next(s for s in synths if not s.locked)
    assert forked.combine == "limit_then_average"
    assert panel._selected_id == forked.id


def test_synthesis_perspective_weights_sum_and_only(window, qtbot, monkeypatch) -> None:
    from PySide6.QtWidgets import QCheckBox, QSlider, QToolButton

    api = window.api
    finance = api.add_view_point("Finance")
    api.add_view_point("Ops")
    window.show_stage("synthesis")
    panel = window.synthesis_panel
    std = api.decision.standard_synthesizer()
    panel._selected_id = std.id
    panel.refresh()
    monkeypatch.setattr(panel, "_confirm_fork_standard", lambda: True)

    rows = panel._vp_rows()
    assert len(rows) >= 3
    checked = [(cb, sl) for cb, sl in rows if cb.isChecked()]
    assert abs(sum(sl.value() for _cb, sl in checked) - 100) <= 1
    assert any(b.text() == "Only" for b in panel.findChildren(QToolButton))

    # Drag path must not rebuild the synthesizer list or full results chrome.
    calls = {"list": 0, "results": 0, "live": 0}
    monkeypatch.setattr(panel, "_refresh_list", lambda: calls.__setitem__("list", calls["list"] + 1))
    monkeypatch.setattr(panel, "_refresh_results", lambda: calls.__setitem__("results", calls["results"] + 1))
    monkeypatch.setattr(
        panel,
        "_schedule_live_scores",
        lambda *_a, **_k: calls.__setitem__("live", calls["live"] + 1),
    )
    first_id = str(checked[0][0].property("vp_id"))
    panel._vp_slider_dragging = True
    panel._on_vp_weight_dragged(first_id)
    assert calls["list"] == 0
    assert calls["results"] == 0
    assert calls["live"] == 1

    # Only keeps one view point and forks off Standard.
    panel._on_vp_only(finance.id)
    syn = api.decision.synthesizer(panel._selected_id)
    assert not syn.locked
    assert syn.view_point_ids == [finance.id]
    assert abs(sum(syn.view_point_weights.values()) - 100.0) < 1e-6

    sole_cb = next(cb for cb, _sl in panel._vp_rows() if cb.isChecked())
    assert isinstance(sole_cb, QCheckBox)
    assert not sole_cb.isEnabled()
    slider = next(sl for cb, sl in panel._vp_rows() if cb is sole_cb)
    assert isinstance(slider, QSlider)
    assert slider.value() == 100

    # Unchecked rows show 0%; re-checking starts at 0%.
    unchecked = [(cb, sl) for cb, sl in panel._vp_rows() if not cb.isChecked()]
    assert unchecked
    for cb, sl in unchecked:
        assert sl.value() == 0
        lbl = panel._vp_weight_label(str(cb.property("vp_id")))
        assert lbl is not None and lbl.text() == "0%"
    reenable = unchecked[0][0]
    reenable_id = str(reenable.property("vp_id"))
    reenable.setChecked(True)
    panel._on_vp_toggled(reenable_id)
    from smanp.synthesis import WEIGHT_EPSILON

    syn = api.decision.synthesizer(panel._selected_id)
    assert reenable_id in syn.view_point_ids
    # Stored as 0–100 float weights; epsilon share → epsilon * 100.
    assert abs(float(syn.view_point_weights.get(reenable_id, -1)) - WEIGHT_EPSILON * 100.0) < 1e-9
    re_sl = next(sl for cb, sl in panel._vp_rows() if str(cb.property("vp_id")) == reenable_id)
    assert re_sl.value() == 0
    assert abs(panel._vp_float_shares[reenable_id] - WEIGHT_EPSILON) < 1e-15


def test_analysis_panel_create_run_expand(window, qtbot) -> None:
    api = window.api
    costs = api.add_cluster("Costs")
    price = api.add_node(costs.id, "Price")
    a = api.add_alternative("Electric")
    b = api.add_alternative("Hybrid")
    api.connect(price.id, a.id)
    api.connect(price.id, b.id)
    key = api.decision.root.list_comparisons()[0]["key"]
    vp = api.decision.view_points[0].id
    api.set_judgment(key, vp, {f"{a.id}|{b.id}": 3})

    item = api.add_analysis("structure_summary", "Network health")
    window.show()
    window.show_stage("analysis")
    panel = window.analysis_panel
    assert window.stack.currentWidget() is panel
    panel._select(item.id)
    assert not panel.list_wrap.isHidden()
    assert not panel.edit_scroll.isHidden()
    assert panel._last_result is not None
    assert panel._last_result["kind"] in ("hierarchy", "network")
    cached = panel._last_result

    panel._toggle_expand()
    assert panel._expanded
    assert panel.list_wrap.isHidden()
    assert panel.edit_scroll.isHidden()
    assert panel._last_result is cached
    panel._on_escape()
    assert not panel._expanded
    assert not panel.list_wrap.isHidden()
    assert panel._last_result is cached

    # Option edits mark results stale until Refresh / re-select.
    api.update_analysis(item.id, options={"insensitivePct": 2.0, "sensitivePct": 20.0})
    panel._options_snapshot = dict(api.decision.analysis(item.id).options)
    panel._mark_stale()
    assert panel._stale
    assert panel._last_result is None
    panel._auto_run()
    assert not panel._stale
    assert panel._last_result is not None
    assert panel._last_result["insensitive_pct"] == 2.0


def test_analysis_panel_switch_clears_stale_widgets(window, qtbot) -> None:
    from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg
    from PySide6.QtWidgets import QLabel

    api = window.api
    costs = api.add_cluster("Costs")
    price = api.add_node(costs.id, "Price")
    a = api.add_alternative("Electric")
    b = api.add_alternative("Hybrid")
    api.connect(price.id, a.id)
    api.connect(price.id, b.id)
    key = api.decision.root.list_comparisons()[0]["key"]
    vp = api.decision.view_points[0].id
    api.set_judgment(key, vp, {f"{a.id}|{b.id}": 3})

    structure = api.add_analysis("structure_summary", "Network health")
    sensitivity = api.add_analysis(
        "node_sensitivity",
        "Price sweep",
        options={"node": "Price", "p0_mode": "fixed", "p0_value": 0.5, "steps": 11},
    )
    window.show()
    window.show_stage("analysis")
    panel = window.analysis_panel

    panel._select(structure.id)
    qtbot.wait(10)
    structure_titles = [
        lab.text()
        for lab in panel.result_wrap.findChildren(QLabel)
        if lab.isVisible() and lab.objectName() == "sheetTitle"
    ]
    assert any("Structure" in text or "hierarchy" in text.lower() or "network" in text.lower() for text in structure_titles)

    panel._select(sensitivity.id)
    qtbot.wait(10)
    visible_titles = [
        lab.text()
        for lab in panel.result_wrap.findChildren(QLabel)
        if lab.isVisible() and lab.objectName() == "sheetTitle"
    ]
    assert visible_titles == ["Price sensitivity"]
    canvases = [
        canvas
        for canvas in panel.result_wrap.findChildren(FigureCanvasQTAgg)
        if canvas.isVisible()
    ]
    assert len(canvases) == 1
    assert canvases[0].height() >= 200
    leftover_structure = [
        lab
        for lab in panel.edit_scroll.findChildren(QLabel)
        if lab.isVisible() and "Insensitive cutoff" in lab.text()
    ]
    assert leftover_structure == []


def test_monte_carlo_results_fit_narrow_pane(window, qtbot) -> None:
    from PySide6.QtWidgets import QLabel

    api = window.api
    costs = api.add_cluster("Costs")
    price = api.add_node(costs.id, "Price")
    a = api.add_alternative("Electric")
    b = api.add_alternative("Hybrid")
    api.connect(price.id, a.id)
    api.connect(price.id, b.id)
    key = api.decision.root.list_comparisons()[0]["key"]
    vp = api.decision.view_points[0].id
    api.set_judgment(key, vp, {f"{a.id}|{b.id}": 3})

    item = api.add_analysis(
        "monte_carlo",
        "Noise check",
        options={"trials": 8, "noisePct": 10.0, "seed": 1},
    )
    window.resize(1280, 800)
    window.show()
    window.show_stage("analysis")
    panel = window.analysis_panel
    panel._select(item.id)
    qtbot.wait(20)

    panel.result_wrap.setFixedWidth(320)
    qtbot.wait(20)
    assert panel.result_scroll.horizontalScrollBar().maximum() == 0

    viewport = panel.result_scroll.viewport()
    scores = [
        lab
        for lab in panel.result_wrap.findChildren(QLabel)
        if lab.isVisible() and "[" in lab.text() and "]" in lab.text()
    ]
    assert scores
    for lab in scores:
        right = lab.mapTo(viewport, lab.rect().topRight()).x()
        assert right <= viewport.width()
        assert lab.text().endswith("]")


def test_chart_analyses_show_results(window, qtbot) -> None:
    from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg
    from PySide6.QtWidgets import QLabel

    api = window.api
    costs = api.add_cluster("Costs")
    price = api.add_node(costs.id, "Price")
    a = api.add_alternative("Electric")
    b = api.add_alternative("Hybrid")
    api.connect(price.id, a.id)
    api.connect(price.id, b.id)
    key = api.decision.root.list_comparisons()[0]["key"]
    vp = api.decision.view_points[0].id
    api.set_judgment(key, vp, {f"{a.id}|{b.id}": 3})
    api.add_view_point("Second")

    sensitivity = api.add_analysis(
        "node_sensitivity",
        "Price sweep",
        options={"node": "Price", "p0_mode": "fixed", "p0_value": 0.5, "steps": 11},
    )
    cohorts = api.add_analysis("cohort_perspectives", "Cohorts", options={"n_clusters": 2})
    window.resize(1280, 800)
    window.show()
    window.show_stage("analysis")
    panel = window.analysis_panel

    panel._select(sensitivity.id)
    qtbot.wait(20)
    titles = [
        lab.text()
        for lab in panel.result_wrap.findChildren(QLabel)
        if lab.isVisible() and lab.objectName() == "sheetTitle"
    ]
    assert titles == ["Price sensitivity"]
    canvases = [
        canvas
        for canvas in panel.result_wrap.findChildren(FigureCanvasQTAgg)
        if canvas.isVisible() and canvas.height() >= 200
    ]
    assert len(canvases) == 1

    panel._select(cohorts.id)
    qtbot.wait(20)
    titles = [
        lab.text()
        for lab in panel.result_wrap.findChildren(QLabel)
        if lab.isVisible() and lab.objectName() == "sheetTitle"
    ]
    assert titles and "cohort" in titles[0]
    canvases = [
        canvas
        for canvas in panel.result_wrap.findChildren(FigureCanvasQTAgg)
        if canvas.isVisible() and canvas.height() >= 200
    ]
    assert len(canvases) == 1


def test_matplotlib_qt_canvas_uses_pyside6() -> None:
    """Package import must select PySide6 before Matplotlib chooses a Qt binding."""
    root = Path(__file__).resolve().parents[1]
    code = """
import smanp
import matplotlib.backends.qt_compat as qc
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg
assert qc.QT_API == "PySide6", qc.QT_API
assert any(base.__module__.startswith("PySide6") for base in FigureCanvasQTAgg.__mro__)
"""
    subprocess.run(
        [sys.executable, "-c", code],
        check=True,
        cwd=root,
        env={**os.environ, "PYTHONPATH": str(root)},
    )


def test_standard_edit_cancel_keeps_standard(window, qtbot, monkeypatch) -> None:
    from PySide6.QtWidgets import QMessageBox

    api = window.api
    window.show_stage("synthesis")
    panel = window.synthesis_panel
    std = api.decision.standard_synthesizer()
    panel._selected_id = std.id
    panel.refresh()

    monkeypatch.setattr(
        QMessageBox,
        "question",
        lambda *args, **kwargs: QMessageBox.StandardButton.No,
    )
    panel.limit_combo.setCurrentIndex(panel.limit_combo.findData("limit_sinks"))

    assert len(api.list_synthesizers()) == 1
    assert std.limit_method == "calculus"
    assert panel._selected_id == std.id
    assert panel.limit_combo.currentData() == "calculus"


def test_nav_history_viewpoints_jump_back_forward(window, qtbot) -> None:
    from smanp.ui.main_window import Place

    window.show_stage("synthesis")
    assert window.current_place() == Place("synthesis", "synthesizers")

    window.synthesis_panel.goto_setup_viewpoints.emit()
    assert window.current_place() == Place("setup", "viewpoints")
    assert window.stack.currentWidget() is window.setup_panel
    assert window.setup_panel._sub == "viewpoints"
    assert window.act_back.isEnabled()
    assert not window.act_forward.isEnabled()
    assert window._nav_back[-1] == Place("synthesis", "synthesizers")

    window._nav_go_back()
    assert window.current_place() == Place("synthesis", "synthesizers")
    assert window.act_forward.isEnabled()

    window._nav_go_forward()
    assert window.current_place() == Place("setup", "viewpoints")


def test_nav_history_forward_cleared_on_new_move(window, qtbot) -> None:
    from smanp.ui.main_window import Place

    window.show_stage("synthesis")
    window.synthesis_panel.goto_setup_viewpoints.emit()
    window._nav_go_back()
    assert window.act_forward.isEnabled()

    window.show_stage("data")
    assert window.current_place() == Place("data")
    assert not window.act_forward.isEnabled()
    assert window.act_back.isEnabled()


def test_nav_history_cleared_on_new(window, qtbot) -> None:
    window.show_stage("synthesis")
    window.synthesis_panel.goto_setup_viewpoints.emit()
    assert window.act_back.isEnabled()

    window._new()
    assert window.current_place().stage == "setup"
    assert not window.act_back.isEnabled()
    assert not window.act_forward.isEnabled()


def test_cross_links_jump_and_back(window, qtbot) -> None:
    from smanp.ui.main_window import Place

    window.show_stage("analysis")
    window.analysis_panel.goto_synthesis.emit()
    assert window.current_place() == Place("synthesis", "synthesizers")
    window._nav_go_back()
    assert window.current_place() == Place("analysis")

    window.show_stage("data")
    window.data_panel.goto_setup_viewpoints.emit()
    assert window.current_place() == Place("setup", "viewpoints")

    window.show_stage("synthesis")
    window.synthesis_panel.goto_structure.emit()
    assert window.current_place() == Place("structure")

    window._show_config()
    window.config_panel.goto_structure.emit()
    assert window.current_place() == Place("structure")

    window.show_stage("structure")
    window.structure_panel.goto_setup_alts.emit()
    assert window.current_place() == Place("setup", "alts")

    window.setup_panel.show_sub("alts")
    window.setup_panel._on_setup_cross_link("#files")
    assert window.current_place() == Place("setup", "files")
    window.setup_panel._on_setup_cross_link("#viewpoints")
    assert window.current_place() == Place("setup", "viewpoints")
