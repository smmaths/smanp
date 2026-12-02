# Run 2 — after the first four guidance updates

Context read: `examples/big-burger-guidance-test/decision-context.md` (one document; the protocol allows more).

## Suggest

`suggested.plan.yaml` / `suggested.brief.html`

- Cited that context document.
- `dense_network`, `feedback: alternative`, merits `none`, mode `v1` (no debate; no subnets in the plan).
- Proposed the context themes plus **Loyalty Programs** and **Mobile Ordering**.
- Stated the link list is a **sample**, not the full sketch.

## Chat review

`human-review.md` → `confirmed.plan.yaml` / `confirmed.brief.html`

- Drop the two extra nodes. HTML had no node-delete control; the edit was chat → new plan.
- All nine view points left included.
- Link list stayed a sample, with the classic edge list to be supplied after apply.

## Build and synthesis

`BigBurger-guided.smanp` via `apply-plan` (mode `v1`). Then the classic edge list (682 links, 208 comparisons) and remapped judgments from `examples/BigBurger-v2.smanp` (1872 slots).

| Stage | McDonald's | Burger King | Wendy's |
| --- | --- | --- | --- |
| Applied plan only (sample links, no judgments) | 0.667 | 0.167 | 0.167 |
| After densify + copied judgments, Standard | 0.617 | 0.241 | 0.142 |
| BigBurger-v2 Standard | 0.617 | 0.241 | 0.142 |
| Guided Default only | 0.634 | 0.233 | 0.133 |
| BigBurger-v2 Default only | 0.634 | 0.233 | 0.133 |

Deltas after the copy are numerical noise (~1e-16). Ranks match: McDonald's, then Burger King, then Wendy's.

## Why the numbers do or do not match

They match after the reviewer dropped the extra nodes, the classic edges were supplied, and the same judgments were copied. Mode `v1` vs the reference package's `v2` did not change the scores, because neither model has subnetworks.

They do not match the reference **before** that. The sample link list, with no judgments, already scores about 0.67 / 0.17 / 0.17 because more of the sample edges point at McDonald's. That is not an elicited market share. Leaving Loyalty Programs or Mobile Ordering in, or inventing new judgments, would also move the result.

Numbers: `synthesis-comparison.json`.
