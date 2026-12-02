# Saint Martin ANP — design decision protocol

## Suggest → confirm → build

1. Read design Core (`smanp` packaged design corpus or repo `agent-instructions/design/core/`).
2. Read every Setup context document and attachment the user points at (a package may not exist yet; one file is only a convenience). If none exist, ask. Cite them in the plan.
3. Load Patterns with status `practiced` or `canonical` from `index.yaml` (drafts only if asked).
4. Follow the agent script (defaults; step up with a reason):
   **model_form** (default hierarchy) → **feedback** (default none) → **control_merits** (default none) → **subnetwork_mode** (default v1; stored for later subnets even if this plan has none) → **judgment method** (default pairwise) → **pattern_id**.
5. Write an **influence sketch** before link lists. State whether links are complete, a sample, or supplied later. Put dependence there — do not keyword-stuff “inner”/“outer” into rationale.
6. Write **`plan.yaml`** (do not hand-author HTML). For BCR/BOCR, name `synthesis_formula` + commensurability note.
7. `smanp validate-plan PLAN.yaml`
8. `smanp render-plan PLAN.yaml -o brief.html`
9. Deliver both paths to the human. **Stop. Do not apply.**

## Confirm (chat, then a new plan)

The brief is for reading. HTML checkboxes are view points and attachments only. Structural edits come from chat: edit `plan.yaml`, validate, and re-render. Do not add node-delete controls.

## Implement (after confirmation)

1. Use confirmed `plan.yaml`. HTML export only reflects view-point and attachment toggles. Apply builds exactly the connections listed.
2. If only `brief.html` is given, extract `<script type="application/json" id="plan">`.
3. `smanp apply-plan CONFIRMED.yaml OUT.smanp [--force]`
4. Report built vs deferred (no judgment values; attachment todos in context).

## Data year (only when the user asks for judgments)

Fill local priorities as of the decision’s data year. Do not use later industry structure. The classic hamburger market-share network is about **1999** (locations, price, deals, drive-through; McDonald's ahead of Burger King ahead of Wendy's). State that assumption. Prefer `direct` for a stated intensity story.

## Install / discover skills

```bash
smanp list-agent-skills
smanp list-agent-skills --target cursor
smanp show-agent-skill design-decision-model
smanp install-agent-skill design-decision-model --target cursor
```

## Docs

- `docs/agent-modeling-guidance-decisions.md`
- `docs/agentic-anp-design-guidance.md`
- Corpus: `agent-instructions/design/` (or packaged `smanp/resources/design/`)
