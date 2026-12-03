# v1 formula synthesis

How Saint Martin ANP combines leaf subnetwork alternative scores under **v1** mode (node-attached subnetworks).

## Roles

| Concept | Where it lives | Default |
| --- | --- | --- |
| Host polarity | Host `Node.is_inverted` (migrated from legacy child `Network.is_inverted`) | `false` |
| Invert style | Synthesizer `formula_invert_mode` | `normal` |
| Weight application | Synthesizer `formula_binding` | `multiply` |
| Combine shape | Synthesizer `formula_kind` | `none` |

There is **no** host-name string matching for Costs/Risks/Benefits. Mark inverted hosts explicitly in Structure (red badge).

## Rule A (binder first)

Invert is applied in the **binder** for additive, multiplicative, **and** custom. Custom expressions should combine already-bound host terms with non-negative operators (e.g. `Benefits + Costs + Risks` when Costs and Risks are inverted)—do not also subtract cost hosts in the expression, or you double-invert.

## Binder matrix

For each host, start from the leaf alternative `score` and host weight `w` (normalized over hosts when binding uses weights).

**Not inverted:** `score`, then apply binding (`× w`, `^ w`, or raw).

**Inverted:**

| `formula_binding` | `normal` | `probabilistic` |
| --- | --- | --- |
| `multiply` | `(-score) × w` | `(1 − score) × w` |
| `power` | `(1/score)^w` ≡ `score^(−w)` | `(1 − score)^w` |
| `raw` | `−score` (no `w`) | `1 − score` (no `w`) |

## Formula kinds

- **none** (with v1 hosts): same as additive.
- **additive:** `Σ` bound host values, then shift-normalize if needed.
- **multiplicative:** `Π` bound host values, then normalize.
- **custom:** evaluate `formula_expr` over bound host identifiers, then shift-normalize if needed.

Additive / multiplicative always use multiply / power binding semantics respectively for the weight step; custom uses `formula_binding`. Invert mode applies whenever a host node has `is_inverted`.

## Structure UX

- Filled green badge: subnet present, not inverted.
- Filled red badge: subnet present, inverted (cost/risk-like in formulas).
- Empty badge: no subnet.
- Subtle red outline: inverted node with no subnetwork.
- Toggle via host context menu: **Mark inverted** / **Mark not inverted**.

## Synthesis UX

- **Invert mode** (`Normal` / `Probabilistic`) on non-Standard synthesizers in v1.
- Custom expression field only when kind is custom.
- Weight binding control for custom (and implied for additive/multiplicative).

## Interpreters and combiners

See `docs/new_anp_structures.md`. Node interpreters, combiners, and network interpreters are available in any network; inversion inside the limit matrix applies in **v2**. Each synthesizer has `use_structures` to turn them off for Compare baselines.
