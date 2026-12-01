# Agent brief: create the Car Purchase BCR (ANP v1) model

Use **Saint Martin ANP** tooling: Python package / CLI `smanp`, desktop `smanp-ui`, packages ending in `.smanp`.

## Goal

Create a valid `.smanp` package for the classic SuperDecisions / Saaty tutorial **Car Purchase BCR** model: a two-level **v1** control network with Benefits / Costs / Risks host nodes, each owning a leaf subnetwork that shares the same Alternatives (`American`, `European`, `Japanese`). Attach a non-Standard synthesizer with a BOCR-style formula and verify synthesis ranking.

This brief exercises **v1 mode, leaf-only alternatives, and formula synthesis**. It is the literature verification path for SMAnp’s v1 engine (not a single-network market-share model like Big Burger).

## Reference

- SuperDecisions / Creative Decisions Foundation tutorial literature: **Car Purchase BCR** (Benefits–Costs–Risks control hierarchy with car alternatives). See SuperDecisions manuals (e.g. v28 tutorial materials) and Creative Decisions Foundation ANP teaching examples.
- Out of scope here: National Missile Defense depth; `.sdmod` import.

## Preconditions

- Working directory: the `SMAnp` repo (or any directory where `smanp` is on `PATH` after `pip install -e .`).
- Prefer a short Python script that calls `smanp.library.DecisionAPI` (same library as the CLI).
- Output path (unless the user specifies another): `examples/CarPurchase-BCR.smanp`.

## Model facts (use these exact names)

**Decision name:** `Car Purchase BCR`

**Subnetwork mode:** `v1`

**Root control network**

| Cluster | Nodes |
| --- | --- |
| Goal | Purchase |
| Merits | Benefits, Costs, Risks |

Connections: `Purchase` → `Benefits`, `Purchase` → `Costs`, `Purchase` → `Risks`.

After creating v1 subnetworks under Benefits / Costs / Risks, the root **must not** carry decision Alternatives (control network). Alternatives live only in leaf subnets.

**Shared leaf alternatives** (exact names):

1. `American`
2. `European`
3. `Japanese`

**Leaf subnetworks** (one under each merit host)

| Host | Leaf network name | Criteria cluster nodes |
| --- | --- | --- |
| Benefits | Benefits factors | Quality, Style |
| Costs | Costs factors | Price, Maintenance |
| Risks | Risks factors | Reliability, Safety |

In each leaf: add a `Goal` cluster with node `Focus`; connect `Focus` → each criterion; connect every criterion → all three alternatives. Pairwise among criteria is w.r.t. `Focus` (not a multi-cluster comparison). No further nested subnetworks.

**Invert flags:** after creating subnets, mark **Costs** and **Risks** children inverted (`is_inverted=true`; Structure badge red). Benefits stays not inverted (green). See `docs/v1-formula-synthesis.md`.

**Synthesizer**

- Name: `BCR Ideal`
- `formula_kind`: `custom`
- `formula_expr`: `Benefits + Costs + Risks` (invert is in the binder—do not subtract Costs/Risks in the expression)
- `formula_binding`: `multiply`
- `formula_invert_mode`: `normal`
- Combine / limit: defaults (`average_then_limit`, `calculus`) are fine

**Documented judgments** (pairwise, Saaty 1–9; entry `A|B` = how much A is preferred to B w.r.t. the parent)

Control network (`Purchase` → Merits):

| Pair | Value |
| --- | --- |
| Benefits\|Costs | 3 |
| Benefits\|Risks | 5 |
| Costs\|Risks | 2 |

Benefits leaf (`Quality` / `Style` → Alternatives), favor Japanese:

| Comparison | Pair | Value |
| --- | --- | --- |
| Quality → Alts | Japanese\|European | 3 |
| Quality → Alts | Japanese\|American | 5 |
| Quality → Alts | European\|American | 2 |
| Style → Alts | Japanese\|European | 2 |
| Style → Alts | Japanese\|American | 4 |
| Style → Alts | European\|American | 2 |
| Focus → Criteria | Quality\|Style | 2 |

Costs leaf (higher cost priority = worse under the subtractive formula), favor American as most costly:

| Comparison | Pair | Value |
| --- | --- | --- |
| Price → Alts | American\|European | 3 |
| Price → Alts | American\|Japanese | 5 |
| Price → Alts | European\|Japanese | 2 |
| Maintenance → Alts | American\|European | 2 |
| Maintenance → Alts | American\|Japanese | 4 |
| Maintenance → Alts | European\|Japanese | 2 |
| Focus → Criteria | Price\|Maintenance | 3 |

Risks leaf (higher risk priority = worse), favor European as riskiest:

| Comparison | Pair | Value |
| --- | --- | --- |
| Reliability → Alts | European\|American | 3 |
| Reliability → Alts | European\|Japanese | 5 |
| Reliability → Alts | American\|Japanese | 2 |
| Safety → Alts | European\|American | 2 |
| Safety → Alts | European\|Japanese | 4 |
| Safety → Alts | American\|Japanese | 2 |
| Focus → Criteria | Reliability\|Safety | 2 |

Expected synthesis order under `BCR Ideal`: **Japanese > European > American** (approximate scores may vary slightly with limit method; order must hold).

## Procedure

### 1. Create package, context, view point, mode

```bash
mkdir -p examples
smanp init examples/CarPurchase-BCR.smanp --name "Car Purchase BCR" --force
smanp set-mode examples/CarPurchase-BCR.smanp v1
smanp add-view-point examples/CarPurchase-BCR.smanp "Default"
```

Write context (`smanp set-context`) noting: Car Purchase BCR teaching example; v1 control network Benefits/Costs/Risks; shared alternatives American / European / Japanese; formula `Benefits - Costs - Risks`.

### 2. Root structure (no alternatives yet, or clear them after first subnet)

```bash
# Prefer DecisionAPI in a script:
# - add_cluster Goal / Merits
# - add_node Purchase, Benefits, Costs, Risks
# - connect Purchase → each merit
```

Optional: add Alternatives first so `_seed_v1_leaf_alternatives` copies them into leaves; they will be cleared from the root when the first v1 child is created.

```bash
smanp add-alt examples/CarPurchase-BCR.smanp American
smanp add-alt examples/CarPurchase-BCR.smanp European
smanp add-alt examples/CarPurchase-BCR.smanp Japanese
```

### 3. Create v1 subnetworks and leaf structure

For each merit node id:

```bash
smanp create-subnet examples/CarPurchase-BCR.smanp --parent-node <merit_node_id> --name "<Merit> factors"
```

In each child network (`--network <child_id>`):

1. Ensure Alternatives are American / European / Japanese (Setup sync / `sync_v1_leaf_alternatives` via library). Creating later sibling subnets should copy from an existing leaf.
2. Add Goal/`Focus` and Criteria cluster + two criterion nodes (table above).
3. Connect Focus → each criterion; each criterion → each alternative.

### 4. Enter judgments

Use `smanp set-judgment` or `DecisionAPI.set_judgment` with the pairwise tables above. Comparison keys come from `list-comparisons` / `Network.comparison_key_*`. Set method to `pairwise` when needed (`set-method`).

Control pairwise is w.r.t. `Purchase` into the Merits cluster. Leaf pairwise is w.r.t. each criterion into Alternatives, plus cluster comparisons among Criteria.

### 5. Add formula synthesizer

```bash
# After create-subnet for Costs and Risks:
smanp set-subnet-inverted examples/CarPurchase-BCR.smanp true --parent-node <costs_node_id>
smanp set-subnet-inverted examples/CarPurchase-BCR.smanp true --parent-node <risks_node_id>

smanp add-synthesizer examples/CarPurchase-BCR.smanp "BCR Ideal" \
  --formula-kind custom \
  --formula-expr "Benefits + Costs + Risks" \
  --formula-binding multiply \
  --formula-invert-mode normal
```

### 6. Save and verify

```bash
smanp info examples/CarPurchase-BCR.smanp
smanp list-synthesizers examples/CarPurchase-BCR.smanp
smanp synthesize examples/CarPurchase-BCR.smanp --synthesizer "BCR Ideal"
```

Checklist:

- [ ] `subnetwork_mode` is `v1`
- [ ] Root has hosts Benefits, Costs, Risks each with a v1 subnet; root Alternatives empty / unused for synthesis
- [ ] Every leaf has Alternatives American, European, Japanese
- [ ] Costs and Risks subnetworks have `is_inverted=true`; Benefits does not
- [ ] Synthesizer `BCR Ideal` has `formula_kind=custom`, `formula_binding=multiply`, `formula_invert_mode=normal`, expression `Benefits + Costs + Risks`
- [ ] Synthesis ranks Japanese first, then European, then American
- [ ] Package saved at `examples/CarPurchase-BCR.smanp`

## Notes for agents

- Mode toggle is non-destructive: v1 and v2 indexes are both kept; Structure toolbar switches which UX/synthesis path is active.
- Setup → Alternatives in v1 with subnets edits the **shared leaf** set and syncs all leaves.
- v2 mode ignores formulas; this example must stay in v1.
