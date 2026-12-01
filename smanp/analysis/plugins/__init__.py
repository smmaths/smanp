from __future__ import annotations

from smanp.analysis.plugins.cohorts import PerspectiveCohorts
from smanp.analysis.plugins.influence import InfluenceAnalysis
from smanp.analysis.plugins.monte_carlo import SupermatrixMonteCarlo
from smanp.analysis.plugins.node_sensitivity import NodeSensitivityAnalysis
from smanp.analysis.plugins.rank_stability import RankStabilityAnalysis
from smanp.analysis.plugins.structure import StructureAnalysis


def register_builtins() -> None:
    from smanp.analysis.registry import register

    for plugin in (
        NodeSensitivityAnalysis(),
        InfluenceAnalysis(),
        RankStabilityAnalysis(),
        SupermatrixMonteCarlo(),
        StructureAnalysis(),
        PerspectiveCohorts(),
    ):
        register(plugin)
