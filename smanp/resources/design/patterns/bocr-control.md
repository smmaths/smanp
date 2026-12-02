# Pattern: bocr-control

**Status:** draft (see `index.yaml`)

## When

BOCR/BCR merits + control + decision subnets (mode-agnostic framing).

## When not

Single-network decision with no merit control.

## Three-phase outline (SuperDecisions / Rokou)

1. **Strategic / subjective** — rate merits (often via top alternative on each merit) against strategic criteria.
2. **Merit control** — Benefits, Opportunities, Costs, Risks control systems (omit a merit if unimportant). Prefer **identical cluster labels** across control criteria when comparing the same decision structure under different merits (Saaty).
3. **Objective decision nets** — decision subnetworks under control criteria with the alternatives.

## Formulas (contested)

Name the formula in `framework.synthesis_formula`. Literature includes multiplicative `BO/CR`, additive-subtractive `bB+oO−cC−rR`, and probabilistic variants. Wijnmalen warns that usual formulas can be meaningless unless B, O, C, and R are commensurate. SMAnp invert-and-sum is an implementation for BCR-style hosts — say so explicitly.

## Skeleton

Fill clusters/nodes/links in `plan.yaml` after choosing axes. Keep influence direction consistent. Leave status draft until a full BOCR exemplar exists in-repo.
