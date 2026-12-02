# Design playbook

## Suggest → confirm → build

1. **Suggest:** Read every relevant Setup context document and attachment the user points at. A package may not exist yet; one context file is only a convenience. If none exist, ask. Follow the agent script (below). Write an **influence sketch** before filling link lists, and say whether those links are complete, a sample, or still to come. Write `plan.yaml`. Run `smanp validate-plan` then `smanp render-plan PLAN.yaml -o brief.html`. Hand the human both files. Cite which documents the proposal used. **Stop.**
2. **Confirm:** The HTML brief is for reading the proposal. Checkboxes cover view points and attachments only. Structural edits (nodes, links, axes) are chat instructions: edit `plan.yaml`, re-validate, and re-render. Do not add node-delete controls to the brief.
3. **Build:** `smanp apply-plan CONFIRMED.yaml OUT.smanp`. Apply builds exactly the connections in the plan. No judgment **values** in this phase; methods may be set.

Judgment values come only after the user asks for data. Score them as of the decision’s **data year** (see `judgment-methods.md`). If the user names a year, or the source model was last filled then, do not import later industry structure. The classic hamburger market-share network was last updated with data about **1999**: drive-through, price, deals, and location dominate; delivery apps and later nutrition rules do not.

Do not hand-author HTML. Do not mutate a package until confirmed.

## Setup-first gate

Before proposing structure, read every context document and attachment available (chat files or an existing package). There may be more than one. Ask if alternatives, view points, or the decision itself are missing. Cite those sources, or state assumptions, in `framework.discussion`.

## Agent script (defaults; step up with a reason)

One script — do not search a grid of independent fields:

1. **`model_form`** — default `hierarchy`. See `complexity-ladder.md`.
2. **`feedback`** — default `none`. Hierarchy forbids anything else. Modifier only.
3. **`control_merits`** — default `none`. Use `bcr` / `bocr` when separating merit control.
4. **`subnetwork_mode`** — default `v1`. The mode is stored on the package and is the rule for subnetworks added later, even when this plan has none. If there are no subnets now, keep `v1` unless the user wants `v2` as that future rule, and do not spend the brief arguing it. Prefer `v2` only with a concrete connection-local or subnet-feedback need.
5. **`default_judgment_method`** — default `pairwise` (+ overrides). See `judgment-methods.md`.
6. Pick `pattern_id` from `index.yaml` (`practiced` / `canonical`).

Record rejected options in `framework.rejected_alternatives`.

Spoken line: “a sparse network” or “a dense network; the alternatives also feed back,” then merits, mode, and judgment method.

## Influence sketch (before links)

Write `framework.influence_sketch` as a short table or “A influences B” lines (Saaty / SuperDecisions influence layout). Put inner vs outer dependence **here**. Do not satisfy a keyword check by pasting the words “inner” or “outer” into `rationale`.

In `framework.discussion` or the sketch, state one of:

- links in the plan are **complete**
- links in the plan are a **sample** of the sketch
- links will be **supplied later** (for example a user edge list after confirm)

Apply builds exactly the connections listed. A sketch is not a reason to omit edges you intend to build, and it is not a reason to paste hundreds of edges into `plan.yaml` when the user will supply the list. Do not add a densify step to this script.

## BCR / BOCR formulas

When `control_merits` is `bcr` or `bocr`, set `framework.synthesis_formula` with a **name**, **expr**, and **note** on commensurability. Literature lists several formulas (multiplicative, additive-subtractive, probabilistic); SMAnp invert-and-sum is an implementation. Do not crown one formula as universal.

## Install skills (for users / agents)

```text
User: What smanp agent skills can I install for Claude?
→ smanp list-agent-skills --target claude

User: Install the design skill for Cursor in this project
→ smanp install-agent-skill design-decision-model --target cursor --project .
```

## Validity bars

### Design-time (in the plan / brief)

When `model_form` is a network, or `control_merits` ≠ `none`, include:

- Who is proposing / authoring the model (agent + human, or named experts).
- Factor (cluster/node) definitions and sources.
- Influence sketch (above).
- Example comparison questions, including an inner-dependence question when inner links exist.
- Note that **cluster comparisons** later must preserve intended dependence (wrong cluster weights can erase it — Cooper).

### Later reporting / analysis (do not invent numbers now)

Consistency, weighted/limit priorities, sensitivity, full Mu–Cooper reporting checklist. Suggest analyses via `analysis-map.md` (`structure_summary`, sensitivity / rank stability as defaults for networks or BOCR).
