---
name: design-decision-model
description: >-
  Suggest Saint Martin ANP model structures (model form, feedback, BOCR, v1/v2,
  judgment methods), write plan.yaml, render HTML brief for human review, and
  apply-plan only after confirm.
---

# Design decision model (Cursor)

Follow the shared protocol in `common.md` (installed beside this file, or read from the SMAnp package resources).

## Must

- Read every Setup context document and attachment first, even when no `.smanp` exists yet. Ask if none. Cite them.
- Script: model form → feedback → merits → v1/v2 → judgment methods → pattern (defaults: hierarchy, none, none, v1, pairwise). Mode is stored for later subnets; do not debate it when there are none.
- Write an influence sketch before links and say whether the link list is complete, a sample, or supplied later. For BCR/BOCR name the synthesis formula.
- Output `plan.yaml` then `smanp render-plan`; never apply until the user confirms.
- Structural edits come from chat (edit the plan and re-render). HTML toggles are view points and attachments only.
- Prefer practiced/canonical patterns; ignore `periphery/` unless asked.

## CLI

```bash
smanp validate-plan PLAN.yaml
smanp render-plan PLAN.yaml -o brief.html
smanp apply-plan PLAN.yaml OUT.smanp
```
