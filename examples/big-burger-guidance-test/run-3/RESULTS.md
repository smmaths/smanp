# Run 3 — local priorities from view-point definitions

Same confirmed structure as run 2 (classic clusters, nodes, and edges). Judgments were **not** copied from `examples/BigBurger-v2.smanp`.

Each of the nine view points in `decision-context.md` got a **direct** local priority on every comparison (1872 slots). The script is `fill_viewpoint_priorities.py`.

## How a view point becomes a priority

Read only from that view point’s sentence:

- **Cluster comparisons.** Clusters named by the role get a higher direct score (Marketing Mix for the Marketing Director, Traits and Public Health for the Operations Manager, and so on). Unnamed clusters stay at 1.
- **Other node comparisons.** Nodes named by the role get a higher score (Price, Product, Location, Deals for the Marketing Director; Recycling, Waste Disposal, Over Packaging for the Sustainability Officer). The rest stay at 1. Default leaves these equal.
- **Alternative comparisons.** A relative chain story for that role, renormalized over whichever chains are in the comparison:

| View point | McDonald's | Burger King | Wendy's | Why this story |
| --- | --- | --- | --- | --- |
| Default | 0.45 | 0.30 | 0.25 | Balanced baseline, mild scale lead |
| Marketing Director | 0.55 | 0.28 | 0.17 | Brand and mix scale |
| Operations Manager | 0.40 | 0.25 | 0.35 | Execution, not brand scale |
| Franchisee | 0.50 | 0.30 | 0.20 | Deals, location, short-term scale |
| Consumer Advocate | 0.32 | 0.24 | 0.44 | Nutrition, packaging, family/student |
| Public Health Expert | 0.33 | 0.25 | 0.42 | Food, personnel, site |
| Sustainability Officer | 0.34 | 0.28 | 0.38 | Packaging and waste |
| Foodie | 0.22 | 0.36 | 0.42 | Product and experience |
| Customizer | 0.48 | 0.22 | 0.30 | Delivery and deals |

These ratios are assumptions from the role text. They are not measurements and not the published Big Burger pairwise tables.

## Scores

Standard averages the nine view points with equal weight.

| Synthesizer | McDonald's | Burger King | Wendy's | Rank |
| --- | --- | --- | --- | --- |
| Viewpoint model, Standard | 0.394 | 0.280 | 0.326 | McDonald's, Wendy's, Burger King |
| Viewpoint model, Default only | 0.436 | 0.306 | 0.258 | McDonald's, Burger King, Wendy's |
| BigBurger-v2, Standard | 0.617 | 0.241 | 0.142 | McDonald's, Burger King, Wendy's |
| BigBurger-v2, Default only | 0.634 | 0.233 | 0.133 | McDonald's, Burger King, Wendy's |

Single-role results from this run:

| View point | Leader | McDonald's | Burger King | Wendy's |
| --- | --- | --- | --- | --- |
| Marketing Director | McDonald's | 0.531 | 0.290 | 0.179 |
| Franchisee | McDonald's | 0.487 | 0.306 | 0.207 |
| Customizer | McDonald's | 0.469 | 0.226 | 0.305 |
| Operations Manager | McDonald's | 0.396 | 0.254 | 0.350 |
| Sustainability Officer | Wendy's | 0.340 | 0.283 | 0.377 |
| Public Health Expert | Wendy's | 0.331 | 0.254 | 0.414 |
| Consumer Advocate | Wendy's | 0.322 | 0.245 | 0.433 |
| Foodie | Wendy's | 0.225 | 0.360 | 0.415 |

## Why this differs from BigBurger-v2

The network is the same. The local priorities are not.

BigBurger-v2 is a fixed pairwise data set. Its Standard result is a strong McDonald's lead (about 0.62 / 0.24 / 0.14) because those judgments say so, including inside a single Default view point.

This run’s Default view point is a mild 0.45 / 0.30 / 0.25 chain story with equal cluster weights, so Default only is about 0.44 / 0.31 / 0.26. Standard then averages that with roles that pull the other way. Consumer Advocate, Public Health, Sustainability, and Foodie put Wendy's first. Those four are enough to lift Wendy's above Burger King in the equal-weight average (0.33 vs 0.28) and to cut McDonald's from about 0.62 to about 0.39.

A different reading of the same sentences (a stronger McDonald's baseline, or unequal view-point weights) would move these scores again. The gap versus v2 is the judgment source, not the clusters or the edges.
