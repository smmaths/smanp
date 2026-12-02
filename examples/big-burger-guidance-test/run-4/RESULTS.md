# Run 4 — view-point priorities as of 1999

Guidance now says: when filling judgments, use the decision’s data year. For this hamburger network that year is about **1999**. The rule is in `agent-instructions/design/core/judgment-methods.md` and the design playbook.

Same classic structure as run 2. Direct local priorities on all 1,872 comparisons. Nothing copied from `BigBurger-v2.smanp`. Script: `fill_viewpoint_priorities.py`.

## 1999 assumptions

Share order stays McDonald's, then Burger King, then Wendy's, for every role. Locations, price, deals, and drive-through are the strong factors. A role that cares about nutrition, packaging, or fresh product (Wendy's advertising in that period) may narrow McDonald's lead. It does not reverse the order. Delivery is not boosted. Customizer means having it your way at the counter, so Burger King gets a lift there, not an app.

## Scores

| Synthesizer | McDonald's | Burger King | Wendy's |
| --- | --- | --- | --- |
| 1999 model, Standard | 0.499 | 0.285 | 0.215 |
| 1999 model, Default only | 0.521 | 0.285 | 0.194 |
| Run 3 (undated roles), Standard | 0.394 | 0.280 | 0.326 |
| BigBurger-v2, Standard | 0.617 | 0.241 | 0.142 |
| BigBurger-v2, Default only | 0.634 | 0.233 | 0.133 |

Every 1999 role keeps the same rank: McDonald's, Burger King, Wendy's. The closest role to a tie is the Foodie (0.41 / 0.30 / 0.28). The widest McDonald's lead is the Marketing Director (0.59 / 0.26 / 0.15).

## Why this still differs from BigBurger-v2

The order now matches v2. The gap is smaller because these are mild direct stories averaged across nine roles, not the published pairwise set. v2 Standard is about 0.62 / 0.24 / 0.14. This Standard is about 0.50 / 0.29 / 0.22.

Run 3, which scored the same roles with later-era emphasis (delivery, packaging, nutrition strong enough to put Wendy's first), ranked Wendy's above Burger King. Dating the data to 1999 removes that reversal.
