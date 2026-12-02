# Analysis map

Map decision questions → SMAnp analysis type ids (`smanp list-analysis-types`):

| Question | Type id |
| --- | --- |
| Is the network healthy / well formed? | `structure_summary` (StructureAnalysis) |
| Who/what drives the winner? | `influence` |
| Is the ranking fragile to a node? | `node_sensitivity` |
| Uncertainty in judgments? | `monte_carlo` |
| Rank order stability? | `rank_stability` |
| Perspective / cohort differences? | `cohorts` |

For `sparse_network` / `dense_network`, or BOCR ≠ none, default-suggest at least structure summary + sensitivity or rank stability in `suggested_analyses`.

## Validity items without a dedicated analysis id

Cluster comparisons and limit / global priorities are Mu–Cooper validity concerns. They are not separate `list-analysis-types` ids today. Call them out in the plan discussion for later Data/Synthesis/Reports work; wrong cluster weights can erase intended dependence (Cooper).
