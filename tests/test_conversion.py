from pathlib import Path

import pytest

from smanp.cli.main import main
from smanp.library import DecisionAPI, PreparedSynthesisSession


def example(name):
    api = DecisionAPI()
    api.open(Path("examples") / (name + ".smanp"))
    return api


def equivalent(a, b):
    assert [s.id for s in a.list_synthesizers()] == [
        s.id for s in b.list_synthesizers()
    ]
    for syn in a.list_synthesizers():
        expected = a.synthesize(syn.id)
        actual = b.synthesize(syn.id)
        assert actual["scores"] == pytest.approx(
            expected["scores"], abs=1e-12, rel=1e-12
        )
        assert actual["ranks"] == expected["ranks"]


@pytest.mark.parametrize(
    "name",
    [
        "CarPurchase-BCR",
        "advanced-synthesis/08-municipal-service-desk",
        "advanced-synthesis/13-community-capital-projects",
    ],
)
def test_control_copy(name, tmp_path):
    a = example(name)
    original = a.decision.to_dict()
    raw = a.path.read_bytes()
    a.set_name("Unsaved changes")
    result = a.convert_subnetwork_mode("v2")
    assert not result.approximations
    b = result.api
    assert b.path is None
    assert b.decision.name == "Unsaved changes"
    assert not b.decision.v1_subnetworks
    assert set(b.decision.v2_subnetworks.values()) == set(
        a.decision.v1_subnetworks.values()
    )
    assert len(b.build_survey()["items"]) == len(a.build_survey()["items"])
    for fid, child in b.decision.v2_subnetworks.items():
        root = b.decision.root
        feed = root.connection(fid)
        assert [
            root.alternatives_cluster().node(i).name for i in feed.dest_node_ids
        ] == [n.name for n in b.decision.network(child).alternatives_cluster().nodes]
    equivalent(a, b)
    with pytest.raises(FileExistsError):
        result.save_new(a.path)
    assert a.path.read_bytes() == raw
    saved = result.save_new(tmp_path / "converted")
    b.open(saved)
    equivalent(a, b)
    restored = b.convert_subnetwork_mode("v1")
    assert not restored.approximations
    equivalent(a, restored.api)
    for nid, net in a.decision.networks.items():
        assert b.decision.network(nid).judgments == net.judgments
        assert restored.api.decision.network(nid).to_dict() == net.to_dict()
    b.decision.root.judgments.clear()
    assert (
        a.decision.root.judgments
        == original["networks"][a.decision.root.id]["judgments"]
    )


def test_nested_live_outputs(tmp_path):
    api = DecisionAPI()
    api.new("Nested", subnetwork_mode="v1")
    api.add_alternative("A")
    api.add_alternative("B")
    v1 = api.decision.view_points[0].id
    v2 = api.add_view_point("Second").id
    edits = []

    def branch(net, depth):
        goal = api.add_node(
            api.add_cluster("Goal", network_id=net.id).id, "Focus", network_id=net.id
        )
        if depth:
            cl = api.add_cluster("Factors", network_id=net.id)
            nodes = [
                api.add_node(cl.id, name, network_id=net.id)
                for name in ["Gain", "Cost"]
            ]
            nodes[1].is_inverted = True
        else:
            cl = net.alternatives_cluster()
            nodes = cl.nodes
        for node in nodes:
            api.connect(goal.id, node.id, network_id=net.id)
        key = net.comparison_key_node_cluster(goal.id, cl.id)
        api.set_comparison_method(key, "direct", net.id)
        ids = [n.id for n in nodes]
        edits.append((net.id, key, ids))
        for vp, values in [(v1, [9, 1]), (v2, [0, 1])]:
            api.set_judgment(key, vp, dict(zip(ids, values)), net.id)
        if depth:
            for i, node in enumerate(nodes):
                child = api.create_subnetwork(parent_node_id=node.id, network_id=net.id)
                branch(child, depth - 1 if not i else 0)

    branch(api.decision.root, 2)
    for order in ("average_then_limit", "limit_then_average"):
        for binding in ("multiply", "power", "raw"):
            api.add_synthesizer(
                order + binding,
                combine=order,
                formula_kind="custom",
                formula_expr="Gain + Cost / 2",
                formula_binding=binding,
                formula_invert_mode="probabilistic",
            )
    api.add_synthesizer("Product", formula_kind="multiplicative")
    converted = api.convert_subnetwork_mode("v2")
    copy = DecisionAPI()
    copy.open(converted.save_new(tmp_path / "nested"))
    equivalent(api, copy)
    for obj in (api, copy):
        for nid, key, ids in edits[::2]:
            obj.set_judgment(key, v2, dict(zip(ids, [7, 3])), nid)
        for syn in obj.list_synthesizers():
            obj.update_synthesizer(syn.id, view_point_weights={v1: 0.3, v2: 0.7})
    equivalent(api, copy)
    session = PreparedSynthesisSession()
    for syn in api.list_synthesizers():
        for share in (0, 0.8, 1):
            weights = {v1: share, v2: 1 - share}
            expected = api.synthesize_preview(syn.id, view_point_weights=weights)
            actual = copy.synthesize_preview(
                syn.id, view_point_weights=weights, session=session
            )
            assert actual["scores"] == pytest.approx(expected["scores"])


def test_output_nodes_are_live():
    a = example("CarPurchase-BCR")
    b = a.convert_subnetwork_mode("v2").api
    syn = b.list_synthesizers()[1]
    root = b.decision.root
    node_id = root.output.combiners[syn.id]
    assert "inputs" in root.find_node(node_id)[1].combiner_expr
    b.set_node_combiner(node_id, "custom", expr="1.0")
    assert list(b.synthesize(syn.id)["scores"].values()) == pytest.approx([1 / 3] * 3)
    assert b.synthesize()["scores"] == a.synthesize()["scores"]
    assert b.convert_subnetwork_mode("v1").approximations


def test_reverse_split(tmp_path):
    a = example("advanced-synthesis/09-regional-organics")
    root = a.decision.root
    first = root.connection(next(iter(a.decision.v2_subnetworks)))
    cl = a.add_cluster("Secondary")
    for name in ("Fast", "Slow"):
        conn = a.connect(first.source_node_id, a.add_node(cl.id, name).id)
    child = a.create_subnetwork(connection_id=conn.id)
    for name in ("Fast", "Slow"):
        a.add_alternative(name, network_id=child.id)
    before = a.decision.to_dict()
    result = a.convert_subnetwork_mode("v1")
    assert a.decision.to_dict() == before
    assert all(
        any(fid in line for line in result.approximations)
        for fid in (first.id, conn.id)
    )
    assert any("equal weights" in line for line in result.approximations)
    b = DecisionAPI()
    b.open(result.save_new(tmp_path / "split"))
    assert not b.decision.v2_subnetworks
    assert len(set(b.decision.v1_subnetworks.values())) == len(
        b.decision.v1_subnetworks
    )
    assert set(a.decision.v2_subnetworks.values()) <= set(
        b.decision.v1_subnetworks.values()
    )
    assert set(b.synthesize()["scores"]) == {"Hub", "District", "Contract"}


def test_cli_copy(tmp_path):
    path = tmp_path / "source.smanp"
    target = tmp_path / "target.smanp"
    example("CarPurchase-BCR").save(path)
    before = path.read_bytes()
    assert main(["set-mode", str(path), "v2", "--output", str(target)]) == 0
    assert main(["set-mode", str(path), "v2", "--output", str(path)]) == 1
    assert path.read_bytes() == before
    assert DecisionAPI().open(target).subnetwork_mode == "v2"


def test_dialog_cancel_and_save(qtbot, tmp_path, monkeypatch):
    from PySide6.QtWidgets import QDialog, QFileDialog, QMessageBox
    from smanp.ui.structure_canvas import StructureCanvas

    api = example("CarPurchase-BCR")
    widget = StructureCanvas(api)
    qtbot.addWidget(widget)
    source = api.decision.to_dict()
    target = tmp_path / "ui.smanp"
    monkeypatch.setattr(QDialog, "exec", lambda self: 0)
    monkeypatch.setattr(
        QFileDialog, "getSaveFileName", lambda *a, **kw: (str(target), "")
    )
    monkeypatch.setattr(QMessageBox, "information", lambda *a: None)
    widget.mode_combo.setCurrentIndex(widget.mode_combo.findData("v2"))
    assert widget.mode_combo.currentData() == "v1"
    assert not target.exists()
    monkeypatch.setattr(QDialog, "exec", lambda self: 1)
    widget.mode_combo.setCurrentIndex(widget.mode_combo.findData("v2"))
    assert api.decision.to_dict() == source
    assert DecisionAPI().open(target).subnetwork_mode == "v2"


@pytest.mark.parametrize(
    "name",
    [
        "CarPurchase-BCR",
        "advanced-synthesis/08-municipal-service-desk",
        "advanced-synthesis/13-community-capital-projects",
    ],
)
def test_matching_edits_after_conversion(name, tmp_path):
    a = example(name)
    first = a.decision.view_points[0].id
    second = a.add_view_point("Another perspective").id
    alt = (
        a.decision.network(a.alternatives_network_id()).alternatives_cluster().nodes[0]
    )
    att = a.add_attachment("notes.txt", b"Example", owner=f"alt:{alt.id}")
    converted = a.convert_subnetwork_mode("v2")
    b = DecisionAPI()
    b.open(converted.save_new(tmp_path / "edit"))
    copied = b.decision.root.alternatives_cluster().node_by_name(alt.name)
    assert b.alternative_attachments(copied.id)[0].id == att.id
    assert b.decision.attachment_bytes[att.id] == b"Example"
    for item in a.build_survey()["items"]:
        key, nid = item["key"], item["network_id"]
        ids = [o["id"] for o in item["options"]]
        if item["method"] == "direct":
            values = {oid: float(i + 1) for i, oid in enumerate(ids)}
        elif item["method"] == "pairwise":
            values = {f"{ids[0]}|{other}": 2.0 for other in ids[1:]}
        else:
            continue
        for model in (a, b):
            model.set_judgment(key, second, values.copy(), nid)
    for model in (a, b):
        for syn in model.list_synthesizers():
            model.update_synthesizer(syn.id, view_point_weights={first: 1, second: 3})
    equivalent(a, b)
    b.save()
    b.open(b.path)
    equivalent(a, b)


@pytest.mark.parametrize(
    "name",
    [
        "advanced-synthesis/09-regional-organics",
        "advanced-synthesis/14-bike-share-docks",
    ],
)
def test_native_reverse_reports_and_reopens(name, tmp_path):
    source = example(name)
    before = source.decision.to_dict()
    result = source.convert_subnetwork_mode("v1")
    assert result.approximations
    for fid in source.decision.v2_subnetworks:
        assert any(fid in msg for msg in result.approximations)
    new = DecisionAPI()
    new.open(result.save_new(tmp_path / "reverse"))
    for syn in new.list_synthesizers():
        scores = new.synthesize(syn.id)["scores"]
        assert set(scores) == set(source.synthesize(syn.id)["scores"])
        assert sum(scores.values()) == pytest.approx(1.0)
    assert source.decision.to_dict() == before


def test_failed_save_preserves_source(tmp_path, monkeypatch):
    api = example("CarPurchase-BCR")
    before = api.decision.to_dict()
    result = api.convert_subnetwork_mode("v2")

    def fail(*args):
        raise OSError("no space")

    monkeypatch.setattr(result.api, "save", fail)
    path = tmp_path / "new.smanp"
    with pytest.raises(OSError, match="no space"):
        result.save_new(path)
    assert not path.exists()
    assert api.decision.to_dict() == before


def test_output_integrity_and_synthesizer_lifecycle(tmp_path):
    api = example("CarPurchase-BCR").convert_subnetwork_mode("v2").api
    root = api.decision.root
    syn = api.add_synthesizer("Product", formula_kind="multiplicative")
    output_id = root.output.combiners[syn.id]
    assert root.find_node(output_id)[1].combiner == "multiplicative"
    with pytest.raises(ValueError, match="converted output"):
        api.remove_node(output_id)
    api.remove_synthesizer(syn.id)
    assert syn.id not in root.output.combiners
    alt = root.alternatives_cluster().nodes[0]
    previous = api.synthesize()["scores"][alt.name]
    extra = api.add_alternative("Additional")
    for net, _, _ in api.decision.subnetwork_tree():
        assert net.alternatives_cluster().node_by_name("Additional")
    api.remove_alternative(extra.id)
    assert not any(
        n.alternatives_cluster().node_by_name("Additional")
        for n, _, _ in api.decision.subnetwork_tree()
    )
    api.update_alternative(alt.id, name="Updated")
    api.save(tmp_path / "changed")
    assert DecisionAPI().open(api.path).version == 3
    api.open(api.path)
    assert api.synthesize()["scores"]["Updated"] == previous
    root = api.decision.root
    root.output.combiners.clear()
    with pytest.raises(ValueError, match="missing synthesizer output"):
        api.synthesize()


pytestmark = pytest.mark.usefixtures("review_example_code")
