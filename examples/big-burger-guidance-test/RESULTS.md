# Big Burger guidance-test results

Artifacts in this folder:

| File | Role |
| --- | --- |
| `decision-context.md` | High-level decision context (not classic node tables) |
| `suggested.plan.yaml` / `suggested.brief.html` | Agent suggest phase |
| `human-review.md` | Human edits vs classic |
| `confirmed.plan.yaml` / `confirmed.brief.html` | After human trim |
| `BigBurger-guided.smanp` | Applied + densified + judgments copied from v2 |
| `synthesis-comparison.json` | Numeric scores |

## Suggest → brief

Agent followed the design script from the decision context:

- `model_form: dense_network`, `feedback: alternative`, `control_merits: none`, `subnetwork_mode: v1`
- Proposed classic themes plus two elaborations: **Loyalty Programs**, **Mobile Ordering**
- Listed all nine requested view points
- Included influence sketch + a **thin starter** edge set (not the full classic 682)

## Human HTML / plan changes

Documented in `human-review.md`: removed the two elaborations; kept all view points; require densify from classic edge list after apply.

## Build + synthesis

1. `smanp apply-plan confirmed.plan.yaml BigBurger-guided.smanp` (after fixing apply: Default VP collision; alternatives before connections).
2. Densify with `agent-instructions/big-burger-connections.json` → 208 comparisons (matches classic).
3. Copy remapped pairwise payloads from `examples/BigBurger-v2.smanp` for all shared view points (1872 slots).
4. Synthesize Standard and Default only.

**Original for scores:** `examples/BigBurger-v2.smanp` (filled judgments). Structure-only `examples/BigBurger.smanp` synthesizes to equal thirds and is not a meaningful numeric baseline.

## Score comparison

| Synthesizer | Chain | Guided | Original v2 | Δ |
| --- | --- | --- | --- | --- |
| Standard | McDonald's | 0.617066 | 0.617066 | ~0 |
| Standard | Burger King | 0.240856 | 0.240856 | ~0 |
| Standard | Wendy's | 0.142079 | 0.142079 | ~0 |
| Default only | McDonald's | 0.634031 | 0.634031 | ~0 |
| Default only | Burger King | 0.232831 | 0.232831 | ~0 |
| Default only | Wendy's | 0.133139 | 0.133139 | ~0 |

Ranks identical: McDonald's > Burger King > Wendy's.

### Why they match

After human trim + classic edge densify + judgment copy, the guided package has the **same nodes, comparisons, and remapped judgments** as BigBurger-v2. Residual float noise is numerical only. Mode `v1` vs v2’s `v2` did not matter with no subnetworks.

### Why they would have differed (counterfactuals)

If we had **kept** Loyalty Programs / Mobile Ordering without judgments, or used only the plan’s starter links, scores would diverge (incomplete influence / empty columns). If we had invented new judgments instead of copying v2, ranks could change even with classic structure. Multi-VP Standard vs Default only already differs inside each package (Standard averages nine perspectives).

## Related docs

- Test playbook (how we exercise this): [`docs/agentic-anp-guidance-testing.md`](../../docs/agentic-anp-guidance-testing.md)  
- General product/guidance suggestions from the run: [`guidance-suggestions.md`](guidance-suggestions.md)
