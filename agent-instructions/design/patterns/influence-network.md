# Pattern: influence-network

**Status:** practiced  
**Evidence:** `agent-instructions/create-big-burger.md` · connections: `agent-instructions/big-burger-connections.json`

## When

Market-share or actor-influence stories; single network with themed clusters; alternatives in root Alternatives cluster.

## When not

Strict hierarchy with no peer influence; BOCR control + leaf formulas (use bcr-v1 / bocr-control).

## Axes (Big Burger measured)

- model_form: `dense_network` — 682 directed links on 32 nodes ≈ 0.69 of possible off-diagonal pairs (not sparse).
- feedback: `alternative` — chains influence non-alternative nodes (customers, marketing, …), not only peer alts.
- control_merits: `none`
- subnetwork_mode: no subnets in this pattern; still set `v1` unless the user wants `v2` as the rule for subnetworks added later
- default_judgment_method: `pairwise` with severe pair-count caution
- dependence (in sketch): Customer Group has **no** inner dependence; other clusters may (Marketing Mix, Traits, Indirect Competitors, …); rich outer dependence among clusters

## Skeleton

Themed clusters (customers, marketing, issues, …) + Alternatives; directed influence links only where justified; document influence question consistently. Say whether the plan’s link list is complete, a sample, or to be supplied later (apply builds only the listed connections). Prefer ratings/direct/ranking subsets if pairwise load is unacceptable.
