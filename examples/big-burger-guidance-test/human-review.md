# Human review of suggested.brief.html vs classic Big Burger

Reviewer compared the agent HTML brief to the classic Saaty / SMAnp Big Burger structure (`create-big-burger.md`, `examples/BigBurger-v2.smanp`).

## What matched well

- Single dense influence network, no BOCR (correct for this decision).
- Alternative feedback called out.
- Classic themes and most classic node names.
- Full view-point list from the decision context.

## Human changes (as if toggled / edited from the brief)

These are the edits applied to produce `confirmed.plan.yaml`:

1. **Remove agent elaborations** — drop `Loyalty Programs` (Marketing Mix) and `Mobile Ordering` (Traits). Classic Big Burger does not include them; Customizer can still emphasize Delivery/Deals without a dedicated mobile node.
2. **Keep Customizer view point** — still useful for delivery/deals emphasis even without Mobile Ordering.
3. **Densify structure after apply** — starter links in the plan are too thin vs classic (~682 edges). After apply, wire from `agent-instructions/big-burger-connections.json`.
4. **Uncheck nothing among view points** — keep all nine for a multi-perspective synthesis comparable to BigBurger-v2.
5. **Keep attachment of decision context**; edge-list attachment stays for densify step.
6. **Judgment phase (post-apply)** — copy Default (and other) view-point judgments from `examples/BigBurger-v2.smanp` where node names match, then synthesize. Plan schema still excludes judgment payloads.

## Residual gaps vs classic (accepted for this test)

- Plan cannot carry hundreds of edges comfortably; densify is a post-apply script step (guidance gap).
- Subnetwork mode left at `v1`; BigBurger-v2 package uses `v2` — should not matter with no subnets, but note if scores differ slightly.
