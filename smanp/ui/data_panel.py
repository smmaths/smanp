from __future__ import annotations

from PySide6.QtCore import Signal, Qt
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QMenu,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSplitter,
    QVBoxLayout,
    QWidget,
)

from smanp.catalog import LocalMethod
from smanp.library import DecisionAPI
from smanp.ui.comparison_editors import (
    DirectEditor,
    PairwiseEditor,
    PriorityBars,
    RankingEditor,
    RatingsEditor,
    SimplifiedEditor,
)
from smanp.ui.scroll import install_scroll_gutter
from smanp.ui.widgets import PillChooser


class DataPanel(QWidget):
    changed = Signal()
    goto_setup_viewpoints = Signal()

    def __init__(self, api: DecisionAPI, parent=None) -> None:
        super().__init__(parent)
        self.api = api
        self.network_id = api.decision.root.id
        self.view_point_id: str | None = None
        self.comparison_key: str | None = None
        self._cmp_type = "node"  # node | cluster
        self._loading = False
        self._drafts: dict[tuple, object] = {}

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # --- Cascade bar ---
        cascade = QFrame()
        cascade.setObjectName("cascadeBar")
        cascade_lay = QVBoxLayout(cascade)
        cascade_lay.setContentsMargins(20, 14, 20, 12)
        cascade_lay.setSpacing(10)

        self.crumb = QLabel("Select a comparison path.")
        self.crumb.setObjectName("sheetLead")
        heading = QHBoxLayout()
        heading.addWidget(self.crumb, 1)
        self.survey_button = QPushButton("Survey")
        self.survey_menu = QMenu(self.survey_button)
        self.survey_button.setMenu(self.survey_menu)
        heading.addWidget(self.survey_button)
        cascade_lay.addLayout(heading)

        fields = QHBoxLayout()
        fields.setSpacing(12)

        self.net_combo = PillChooser("Network")
        self.type_combo = PillChooser("Type")
        self.type_combo.addItem("Node → cluster", "node")
        self.type_combo.addItem("Cluster → cluster", "cluster")
        self.source_combo = PillChooser("Source node", grow=True)
        self.dest_combo = PillChooser("Destination cluster", grow=True)
        self.vp_combo = PillChooser("View point", link_href="#viewpoints")
        self.vp_combo.linkActivated.connect(
            lambda _href: self.goto_setup_viewpoints.emit()
        )

        fields.addWidget(self.net_combo)
        fields.addWidget(self.type_combo)
        fields.addWidget(self.source_combo, 1)
        fields.addWidget(self.dest_combo, 1)
        fields.addWidget(self.vp_combo)
        cascade_lay.addLayout(fields)
        root.addWidget(cascade)

        # --- Work: judgments | priorities ---
        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.setChildrenCollapsible(False)

        left = QWidget()
        left.setObjectName("judgmentsPane")
        left_lay = QVBoxLayout(left)
        left_lay.setContentsMargins(20, 18, 16, 24)

        head = QHBoxLayout()
        self.editor_title = QLabel("Judgments")
        self.editor_title.setObjectName("sheetTitle")
        head.addWidget(self.editor_title, 1)
        self.method_pill = QPushButton("Pairwise ▾")
        self.method_pill.setObjectName("pill")
        self.method_pill.setVisible(False)
        self.method_pill.clicked.connect(self._pick_method)
        head.addWidget(self.method_pill, 0, Qt.AlignmentFlag.AlignTop)
        left_lay.addLayout(head)

        self.editor_hint = QLabel("Pick source and destination above.")
        self.editor_hint.setObjectName("sheetLead")
        self.editor_hint.setWordWrap(True)
        left_lay.addWidget(self.editor_hint)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.editor_container = QWidget()
        self.editor_host = QVBoxLayout(self.editor_container)
        self.editor_host.setContentsMargins(0, 0, 0, 0)
        scroll.setWidget(self.editor_container)
        install_scroll_gutter(scroll)
        left_lay.addWidget(scroll, 1)
        splitter.addWidget(left)

        right = QWidget()
        right.setObjectName("prioritiesPane")
        right_lay = QVBoxLayout(right)
        right_lay.setContentsMargins(16, 18, 20, 24)
        pri_title = QLabel("Local priorities")
        pri_title.setObjectName("sheetTitle")
        right_lay.addWidget(pri_title)
        pri_hint = QLabel("Derived from the current comparison and view point.")
        pri_hint.setObjectName("sheetLead")
        pri_hint.setWordWrap(True)
        right_lay.addWidget(pri_hint)
        self.priority_bars = PriorityBars()
        right_lay.addWidget(self.priority_bars, 1)
        splitter.addWidget(right)
        splitter.setStretchFactor(0, 3)
        splitter.setStretchFactor(1, 2)

        root.addWidget(splitter, 1)

        self.net_combo.currentIndexChanged.connect(self._on_network_combo)
        self.type_combo.currentIndexChanged.connect(self._on_type_changed)
        self.source_combo.currentIndexChanged.connect(self._on_cascade_changed)
        self.dest_combo.currentIndexChanged.connect(self._on_cascade_changed)
        self.vp_combo.currentIndexChanged.connect(self._on_vp_changed)

        self.refresh()

    def set_network(self, network_id: str) -> None:
        self.network_id = network_id
        self.refresh()

    def refresh(self) -> None:
        self._loading = True
        try:
            self._refresh_view_points()
            self._refresh_networks()
            self._refresh_sources_and_dests()
            self._load_current_comparison()
        finally:
            self._loading = False

    def _refresh_view_points(self) -> None:
        current = self.view_point_id
        self.vp_combo.blockSignals(True)
        self.vp_combo.clear()
        for vp in self.api.decision.view_points:
            self.vp_combo.addItem(vp.name, vp.id)
        if current:
            idx = self.vp_combo.findData(current)
            if idx >= 0:
                self.vp_combo.setCurrentIndex(idx)
        self.view_point_id = self.vp_combo.currentData()
        self.vp_combo.blockSignals(False)

    def _refresh_networks(self) -> None:
        current = self.network_id
        self.net_combo.blockSignals(True)
        self.net_combo.clear()
        for net in self.api.decision.networks.values():
            label = f"{net.name} (root)" if net.id == self.api.decision.root.id else net.name
            self.net_combo.addItem(label, net.id)
        idx = self.net_combo.findData(current)
        if idx >= 0:
            self.net_combo.setCurrentIndex(idx)
        self.network_id = self.net_combo.currentData() or self.api.decision.root.id
        self.net_combo.blockSignals(False)

    def _source_node_ids(self) -> list[str]:
        net = self.api.decision.network(self.network_id)
        seen: set[str] = set()
        ids: list[str] = []
        for conn in net.connections:
            if not conn.dest_node_ids:
                continue
            if conn.source_node_id in seen:
                continue
            seen.add(conn.source_node_id)
            ids.append(conn.source_node_id)
        return ids

    def _dest_cluster_ids_for_source(self, source_node_id: str) -> list[str]:
        net = self.api.decision.network(self.network_id)
        seen: set[str] = set()
        ids: list[str] = []
        for conn in net.connections:
            if conn.source_node_id != source_node_id or not conn.dest_node_ids:
                continue
            if conn.dest_cluster_id in seen:
                continue
            seen.add(conn.dest_cluster_id)
            ids.append(conn.dest_cluster_id)
        return ids

    def _source_clusters_for_cluster_weights(self) -> list[str]:
        """Clusters that need a cluster-weight comparison (2+ destination clusters)."""
        net = self.api.decision.network(self.network_id)
        return [c.id for c in net.clusters if len(net.cluster_destinations(c.id)) >= 2]

    def _refresh_sources_and_dests(self) -> None:
        self._cmp_type = self.type_combo.currentData() or "node"
        is_node = self._cmp_type == "node"
        self.dest_combo.setVisible(is_node)
        self.source_combo.set_label("Source node" if is_node else "Source cluster")

        prev_source = self.source_combo.currentData()
        prev_dest = self.dest_combo.currentData()

        self.source_combo.blockSignals(True)
        self.dest_combo.blockSignals(True)
        self.source_combo.clear()
        self.dest_combo.clear()

        net = self.api.decision.network(self.network_id)
        if is_node:
            for nid in self._source_node_ids():
                _, node = net.find_node(nid)
                self.source_combo.addItem(node.name, nid)
            if prev_source:
                idx = self.source_combo.findData(prev_source)
                if idx >= 0:
                    self.source_combo.setCurrentIndex(idx)
            source_id = self.source_combo.currentData()
            if source_id:
                for cid in self._dest_cluster_ids_for_source(source_id):
                    self.dest_combo.addItem(net.cluster(cid).name, cid)
                if prev_dest:
                    idx = self.dest_combo.findData(prev_dest)
                    if idx >= 0:
                        self.dest_combo.setCurrentIndex(idx)
        else:
            for cid in self._source_clusters_for_cluster_weights():
                self.source_combo.addItem(net.cluster(cid).name, cid)
            if prev_source:
                idx = self.source_combo.findData(prev_source)
                if idx >= 0:
                    self.source_combo.setCurrentIndex(idx)

        self.source_combo.blockSignals(False)
        self.dest_combo.blockSignals(False)

    def _current_key_and_label(self) -> tuple[str | None, str]:
        net = self.api.decision.network(self.network_id)
        if self._cmp_type == "node":
            source = self.source_combo.currentData()
            dest = self.dest_combo.currentData()
            if not source or not dest:
                return None, "Select a comparison path."
            key = net.comparison_key_node_cluster(source, dest)
            _, node = net.find_node(source)
            return key, f"{node.name} → {net.cluster(dest).name}"
        source = self.source_combo.currentData()
        if not source:
            return None, "Select a comparison path."
        key = net.comparison_key_clusters(source)
        return key, f"Clusters w.r.t. {net.cluster(source).name}"

    def select_comparison(self, key: str) -> None:
        """Reveal the first answered comparison after importing a survey."""
        net = self.api.decision.network(self.network_id)
        comp = next(c for c in net.list_comparisons() if c["key"] == key)
        if comp["kind"] == "clusters":
            self.type_combo.setCurrentIndex(self.type_combo.findData("cluster"))
            self.source_combo.setCurrentIndex(self.source_combo.findData(comp["source_cluster_id"]))
        else:
            self.type_combo.setCurrentIndex(self.type_combo.findData("node"))
            self.source_combo.setCurrentIndex(self.source_combo.findData(comp["source_node_id"]))
            self.dest_combo.setCurrentIndex(self.dest_combo.findData(comp["dest_cluster_id"]))

    def _on_network_combo(self) -> None:
        if self._loading:
            return
        nid = self.net_combo.currentData()
        if nid:
            self.network_id = nid
        self._refresh_sources_and_dests()
        self._load_current_comparison()

    def _on_type_changed(self) -> None:
        if self._loading:
            return
        self._refresh_sources_and_dests()
        self._load_current_comparison()

    def _on_cascade_changed(self) -> None:
        if self._loading:
            return
        if self._cmp_type == "node" and self.sender() is self.source_combo:
            # Rebuild dests for new source
            self._loading = True
            try:
                prev_dest = self.dest_combo.currentData()
                self.dest_combo.blockSignals(True)
                self.dest_combo.clear()
                net = self.api.decision.network(self.network_id)
                source_id = self.source_combo.currentData()
                if source_id:
                    for cid in self._dest_cluster_ids_for_source(source_id):
                        self.dest_combo.addItem(net.cluster(cid).name, cid)
                    if prev_dest:
                        idx = self.dest_combo.findData(prev_dest)
                        if idx >= 0:
                            self.dest_combo.setCurrentIndex(idx)
                self.dest_combo.blockSignals(False)
            finally:
                self._loading = False
        self._load_current_comparison()

    def _on_vp_changed(self) -> None:
        if self._loading:
            return
        self.view_point_id = self.vp_combo.currentData()
        self._load_current_comparison()

    def _clear_editor(self) -> None:
        while self.editor_host.count():
            item = self.editor_host.takeAt(0)
            w = item.widget()
            if w:
                w.deleteLater()

    def _load_current_comparison(self) -> None:
        key, label = self._current_key_and_label()
        self.comparison_key = key
        self.crumb.setText(label if key else "Select a comparison path.")
        self._clear_editor()
        try:
            self.api.require_approved()
        except PermissionError as exc:
            self.comparison_key = None
            self.editor_hint.setText(str(exc))
            self.method_pill.setVisible(False)
            self.priority_bars.set_priorities([])
            return

        if not key:
            self.editor_title.setText("Judgments")
            self.editor_hint.setText("Pick source and destination above.")
            self.method_pill.setVisible(False)
            self.priority_bars.set_priorities([])
            empty = QLabel("Nothing selected yet.")
            empty.setObjectName("sheetLead")
            self.editor_host.addWidget(empty)
            return

        net = self.api.decision.network(self.network_id)
        method_id = net.comparison_methods.get(key, "pairwise")
        try:
            method = self.api.catalog.method(method_id)
        except KeyError:
            self.editor_title.setText(label)
            self.editor_hint.setText(f"Unavailable prioritizer · {method_id}")
            self.method_pill.setVisible(False)
            self.priority_bars.set_priorities([])
            return
        self.editor_title.setText(label)
        self.editor_hint.setText("Enter judgments for this comparison. Click the pill to change method.")
        self.method_pill.setText(f"{method.label} ▾")
        self.method_pill.setVisible(True)

        try:
            options = self.api.comparison_options(self.network_id, key)
        except KeyError:
            options = []
        labels = self._option_labels(options)
        payload = None
        if self.view_point_id:
            payload = net.judgments.get(key, {}).get(self.view_point_id)
            draft_key = (self.network_id, key, self.view_point_id)
            if draft_key in self._drafts:
                payload = self._drafts[draft_key]

        if not options:
            self.editor_host.addWidget(QLabel("No options for this comparison."))
            self._update_priority()
            return

        if isinstance(method, LocalMethod):
            editor = self._plugin_editor(method, payload)
            if method.id in ("ratings", "smmaths.methods:ratings"):
                self.editor_host.addWidget(
                    QLabel("Rating scales are edited in Setup. This comparison uses the current scale words.")
                )
        elif method_id == "pairwise":
            editor = PairwiseEditor(options, labels, payload)
            editor.changed.connect(self._save_payload)
        elif method_id == "simplified":
            editor = SimplifiedEditor(options, labels, payload)
            editor.changed.connect(self._save_payload)
        elif method_id == "direct":
            editor = DirectEditor(options, labels, payload)
            editor.changed.connect(self._save_payload)
        elif method_id == "ratings":
            editor = RatingsEditor(self.api, options, labels, payload)
            editor.changed.connect(self._save_payload)
            editor.scales_changed.connect(self.changed.emit)
        elif method_id in ("ranking", "ranking-ties"):
            editor = RankingEditor(options, labels, payload, ties=method_id == "ranking-ties")
            editor.changed.connect(self._save_payload)
        else:
            editor = QLabel(f"Editor for {method_id}")
        self.editor_host.addWidget(editor)
        self.editor_host.addStretch(1)
        self._update_priority()

    def _pick_method(self) -> None:
        if not self.comparison_key:
            return
        menu = QMenu(self)
        net = self.api.decision.network(self.network_id)
        current = net.comparison_methods.get(self.comparison_key, "pairwise")
        for method in self.api.catalog.methods():
            act = menu.addAction(method.label)
            act.setData(method.id)
            act.setCheckable(True)
            act.setChecked(method.id == current)
        chosen = menu.exec(self.method_pill.mapToGlobal(self.method_pill.rect().bottomLeft()))
        if chosen is None:
            return
        next_method = chosen.data()
        if next_method == current:
            return
        stored = net.judgments.get(self.comparison_key) or {}
        if any(stored.values()):
            answer = QMessageBox.question(
                self,
                "Change method",
                "Changing the method discards the current judgments for this comparison. Continue?",
            )
            if answer != QMessageBox.StandardButton.Yes:
                return
            net.judgments.pop(self.comparison_key, None)
            for key in list(self._drafts):
                if key[0] == self.network_id and key[1] == self.comparison_key:
                    self._drafts.pop(key, None)
        self.api.set_comparison_method(self.comparison_key, next_method, network_id=self.network_id)
        self.changed.emit()
        self._load_current_comparison()

    def _option_labels(self, option_ids: list[str]) -> dict[str, str]:
        net = self.api.decision.network(self.network_id)
        labels: dict[str, str] = {}
        for oid in option_ids:
            try:
                _, node = net.find_node(oid)
                labels[oid] = node.name
            except KeyError:
                try:
                    labels[oid] = net.cluster(oid).name
                except KeyError:
                    labels[oid] = oid
        return labels

    def _plugin_editor(self, method: LocalMethod, payload):
        import importlib

        from smanp.plugin import PriorityContext, calculate
        from smanp.plugin.ui import EditorActions

        reference = getattr(method.plugin, "editor", "")
        if not reference or ":" not in reference:
            return QLabel(f"Editor for {method.id}")
        module_name, symbol = reference.split(":", 1)
        parent = method.plugin.__class__.__module__.rsplit(".", 1)[0]
        try:
            cls = getattr(importlib.import_module(f"{parent}.{module_name}"), symbol)
        except (ImportError, AttributeError) as exc:
            return QLabel(f"Plugin editor unavailable: {exc}")
        net = self.api.decision.network(self.network_id)
        comparison = self.api._comparison(
            net, self.comparison_key, self.view_point_id, self.api.comparison_options(self.network_id, self.comparison_key)
        )
        settings = self.api._plugin_settings(method, net, self.comparison_key)
        from smanp.plugin._host import _configuration

        ctx = PriorityContext(
            network_id=comparison.network_id,
            key=comparison.key,
            view_point_id=comparison.view_point_id,
            options=comparison.options,
            kind=comparison.kind,
            source=comparison.source,
            inverted=comparison.inverted,
            rating_scales=comparison.rating_scales,
            settings=_configuration(method.plugin.Settings, settings),
        )

        def prompt(all_stale):
            from smanp.plugins.markdown_prompt import prioritizer_prompt

            if not self.api.path:
                raise ValueError("Save the decision before copying a prompt.")
            scope = {} if all_stale else dict(
                comparison=comparison.key, view_point=comparison.view_point_id,
                network=comparison.network_id,
            )
            return prioritizer_prompt(self.api.path, api=self.api, selector=self.api.catalog.qualified(method.id), all_stale=all_stale, **scope)

        actions = EditorActions(
            prompt=prompt,
            commit=self._save_payload_ok,
            commit_settings=self._save_settings,
            preview=lambda value: calculate(
                method.plugin,
                value,
                comparison,
                settings=settings,
                capability_id=method.id,
            ),
            set_draft=self._store_draft,
            clear=lambda: self._save_payload(None),
        )
        editor = cls(ctx, actions)
        editor.display(payload)
        return editor

    def _draft_key(self):
        if not self.comparison_key or not self.view_point_id:
            return None
        net = self.api.decision.network(self.network_id)
        return (self.network_id, self.comparison_key, self.view_point_id,
                id(self.api.decision), net.comparison_methods.get(self.comparison_key, "pairwise"))

    def _store_draft(self, draft) -> None:
        key = self._draft_key()
        if key is not None:
            self._drafts[key] = draft

    def _save_settings(self, settings) -> bool:
        from dataclasses import asdict, is_dataclass

        values = asdict(settings) if is_dataclass(settings) else settings
        self.api.set_comparison_settings(self.comparison_key, values, self.network_id)
        self.changed.emit()
        self._load_current_comparison()
        return True

    def _save_payload_ok(self, payload) -> bool:
        self._save_payload(payload)
        return True

    def _save_payload(self, payload) -> None:
        if not self.comparison_key or not self.view_point_id:
            return
        key = self._draft_key()
        try:
            self.api.set_judgment(
                self.comparison_key,
                self.view_point_id,
                payload,
                network_id=self.network_id,
            )
            if key is not None:
                self._drafts.pop(key, None)
        except Exception:
            stored = (
                self.api.decision.network(self.network_id)
                .judgments.get(self.comparison_key, {})
                .get(self.view_point_id)
            )
            if stored != payload:
                raise
        self.changed.emit()
        self._update_priority()

    def _update_priority(self) -> None:
        if not self.comparison_key:
            self.priority_bars.set_priorities([])
            return
        try:
            result = self.api.local_priority(
                self.comparison_key,
                self.view_point_id,
                network_id=self.network_id,
            )
        except Exception:
            self.priority_bars.set_priorities([])
            return
        labels = self._option_labels(list(result.keys()))
        items = sorted(
            ((labels[k], v) for k, v in result.items()),
            key=lambda pair: pair[1],
            reverse=True,
        )
        self.priority_bars.set_priorities(items)
