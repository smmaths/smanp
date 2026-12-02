# Local priority / judgment methods

SMAnp method ids (`smanp methods`):

## Classical (ratio / absolute measurement lineage)

| Id | Prefer when | Caution |
| --- | --- | --- |
| `pairwise` | Ratio tradeoffs; small homogeneous sets (~≤7–9) | Pair explosion; needs homogeneity/clustering |
| `direct` | Known cardinal intensities / measurements | Fake precision without a measurement story |
| `ratings` | Absolute intensities; many alts on fixed criteria; ideal scale; alternatives treated as independent for that criterion | When only relative dominance among few options matters |

Ratings (Rokou / Saaty practice): use when alternatives are independent for the criterion, an ideal exists, or the set is large (pairwise explodes; ratings avoid rank reversal on that scale). **Strategic BOCR merit weights** are typically **ratings** of merits (often via the top alternative on each merit), not pairwise among B/O/C/R.

## Product elicitation (SMAnp tools; not classical ratio-scale peers)

| Id | Prefer when | Caution |
| --- | --- | --- |
| `simplified` | Lighter pairwise-style elicitation UI | Not a substitute for measured data; still pairwise-scale thinking |
| `ranking` | Fast ordinal triage | Loses strength of preference; ties not allowed |
| `ranking-ties` | Ordinal with ties | Still weaker than pairwise/direct for cardinal synthesis claims |

## Data year

When filling local priorities, use the year the decision was about. If the user states a year, or the source model was last updated with data then, judge influence as of that year. Later channels and controversies stay out even if a view-point role would emphasize them today.

The classic three-chain hamburger market-share model is a **1999** data year. In that year McDonald's led Burger King, which led Wendy's, on the back of locations, price and deals, and drive-through. Packaging, nutrition, and “fresh” product claims can narrow that gap for a role that cares about them. They do not reverse the share order. Smartphone ordering, delivery platforms, and loyalty apps are not 1999 factors.

Say the year and the assumption in the model context. Use `direct` when the entry is that stated intensity story rather than an elicited pairwise set.

## Rules

- Defaults may differ **by comparison class** (criteria w.r.t. goal = pairwise; cost = direct; many alts on quality = ratings).
- Dense structures must justify pairwise or switch subsets to ratings/direct/ranking.
- Default method for plans: `pairwise` unless stepped up with a reason.
- Plans store `default_judgment_method` and optional `judgment_overrides`. Apply-plan sets methods where possible; does not enter judgment values.
