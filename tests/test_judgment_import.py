from __future__ import annotations

import numpy as np

from smanp.judgment_import import pairwise_payload_from_weights
from smanp.library import DecisionAPI
from smanp.methods.builtins import PairwiseMethod


def test_pairwise_payload_recovers_weights() -> None:
    options = ["a", "b", "c"]
    weights = {"a": 0.5, "b": 0.3, "c": 0.2}
    payload = pairwise_payload_from_weights(options, weights)
    recovered = PairwiseMethod().local_priority(payload, options)
    for oid in options:
        assert abs(recovered[oid] - weights[oid]) < 1e-9


def test_backfill_from_identity_like_matrix(tmp_path) -> None:
    api = DecisionAPI()
    api.new("Tiny")
    a = api.add_alternative("A")
    b = api.add_alternative("B")
    cl = api.add_cluster("Criteria")
    c1 = api.add_node(cl.id, "C1")
    c2 = api.add_node(cl.id, "C2")
    # Each alternative influences both criteria; each criterion influences both alts
    for src in (a.id, b.id):
        api.connect(src, c1.id)
        api.connect(src, c2.id)
    for src in (c1.id, c2.id):
        api.connect(src, a.id)
        api.connect(src, b.id)

    # Node order: A, B, C1, C2
    # Columns: locals within dest blocks; cluster weights baked into scaled form
    mat = np.array(
        [
            [0.0, 0.4, 0.6, 0.6],
            [0.0, 0.0, 0.4, 0.4],
            [0.7, 0.7, 0.0, 0.0],
            [0.3, 0.3, 0.0, 0.0],
        ],
        dtype=float,
    )
    # Make columns sum to 1 where needed for a scaled look
    # col0: only criteria block used
    mat[:, 0] = [0.0, 0.0, 0.7, 0.3]
    mat[:, 1] = [0.0, 0.0, 0.7, 0.3]
    mat[:, 2] = [0.6, 0.4, 0.0, 0.0]
    mat[:, 3] = [0.6, 0.4, 0.0, 0.0]

    vp = api.decision.view_points[0].id
    result = api.backfill_pairwise_from_supermatrix(mat, view_point_ids=[vp])
    assert result["comparisons_filled"] >= 1

    # C1 → Alternatives should prefer A over B 0.6:0.4
    key = api.decision.root.comparison_key_node_cluster(c1.id, api.decision.root.alternatives_cluster().id)
    pri = api.local_priority(key, vp)
    assert abs(pri[a.id] - 0.6) < 1e-6
    assert abs(pri[b.id] - 0.4) < 1e-6

    path = tmp_path / "tiny.smanp"
    api.save(path)
    loaded = DecisionAPI()
    loaded.open(path)
    assert abs(loaded.local_priority(key, vp)[a.id] - 0.6) < 1e-6
