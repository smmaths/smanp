# Agentic ANP design guidance

**Saint Martin ANP** — a first-class system for AI agents to *suggest* Analytic Network Process structures, for humans to *confirm*, and for agents to *build* `.smanp` packages.

Working agreements: [agent-modeling-guidance-decisions.md](agent-modeling-guidance-decisions.md)  
Corpus root: [agent-instructions/design/](../agent-instructions/design/)  
Literature review (periphery): [literature-review.md](../agent-instructions/design/periphery/literature-review.md)

## 1. Problem and novelty

Classic ANP pedagogy (SuperDecisions manuals, Saaty fundamentals, IJAHP practice papers) teaches humans how to structure networks. Existing SMAnp **execution briefs** (`agent-instructions/create-*.md`) teach agents how to *rebuild known models*. Neither alone answers: given a messy new decision, what structure should an agent propose, how should a human review it, and how does that proposal become a package without silent mutation?

This work introduces **agentic design guidance**: maturity-ranked knowledge, a short model-form ladder with a feedback modifier, schema-backed `plan.yaml`, an interactive HTML brief for review, multi-target installable agent skills, and `apply-plan` that builds Setup/Structure defaults without inventing judgment values.

## 2. Architecture

### Maturity rings

| Ring | Location | Agent load | Change |
| --- | --- | --- | --- |
| Core | `design/core/` | Always | Editorial |
| Patterns | `design/patterns/` + `index.yaml` | `practiced` / `canonical` by default | Promote with evidence |
| Periphery | `design/periphery/` | Never by default | Append-only |

Validity is evidence + repetition + human promote—not automatic scoring.

Execution exemplars (`create-big-burger.md`, `create-car-purchase-bcr.md`) remain phase-3 evidence, not the design playbook. Reports prompts remain a consumer path for generated files, not the knowledge base.

### Packaged copies

Installable wheels include `smanp/resources/design/` and `smanp/resources/agent_skills/`. Editable checkouts prefer `agent-instructions/design/`.

## 3. Design axes (agent script)

Agents follow one script with defaults, stepping up only with a stated reason:

1. **`model_form`** — `hierarchy` → `sparse_network` → `dense_network` (`core/complexity-ladder.md`). Prefer simplest. Default: hierarchy.
2. **`feedback`** — `none` | `alternative` | `general`. Modifier on the form label, not a higher rung. Hierarchy requires `none`. Default: none. Spoken: “a dense network; the alternatives also feed back.”
3. **`control_merits`** — `none` | `bcr` | `bocr`. Default: none.
4. **`subnetwork_mode`** — `v1` | `v2`. Default: v1 (classic tutorials). Prefer v2 only with connection-local or subnet-feedback need.
5. **Local priority methods** — default `pairwise`; overrides per scope (`core/judgment-methods.md`). Classical: pairwise, direct, ratings. Product elicitation: simplified, ranking, ranking-ties.

Then select a `pattern_id` from `index.yaml`. Write an **influence sketch** before link lists. For BCR/BOCR, name `synthesis_formula` and a commensurability note (do not crown one BOCR formula).

Inner vs outer dependence belongs in the influence sketch, not as a separate chip. Do not keyword-check “inner”/“outer” in rationale.

## 4. Suggestion protocol

Encoded in `core/playbook.md` and skill `common.md`:

1. Setup-first when context exists.
2. Run the agent script; write influence sketch; write **`plan.yaml`** (never hand-author HTML).
3. `smanp validate-plan` → `smanp render-plan … -o brief.html`.
4. Deliver both paths; **stop**.
5. After confirmation: `smanp apply-plan` on the confirmed plan (HTML export / embedded `#plan` JSON if needed).

## 5. Artifacts

### `plan.yaml`

Schema: `agent-instructions/design/schemas/plan.schema.json` (packaged at `smanp/resources/plans/plan.schema.json`).

Required sections:

- `meta` — title, decision_name, pattern_id
- `framework` — model_form, feedback, merits, mode, judgment method, rationale (+ optional influence_sketch, synthesis_formula)
- `structure` — alternatives, optional networks/subnets/synthesizer/suggested_analyses
- `view_points` — defaults the human may uncheck
- `attachments` — path/url/todo checklist

Example: `agent-instructions/design/examples/car-purchase-bcr.plan.yaml`.

### HTML brief

`smanp render-plan` generates chips for form, feedback (if not none), merits, mode, and judgment method; influence sketch and formula when present; checkboxes for view points/attachments; embedded plan JSON; “Download edited plan.json”. The plan file remains canonical for apply.

### Apply

`smanp apply-plan PLAN OUT.smanp` creates context, selected view points, structure (including v1 host subnets + invert + synthesizer stub), and attachment todos in context. No judgment values.

## 6. Tooling

```bash
smanp list-agent-skills [--target cursor|claude|chatgpt|generic] [--json]
smanp show-agent-skill design-decision-model
smanp install-agent-skill design-decision-model --target cursor [--user|--project DIR|--dir DIR] [--force]
smanp uninstall-agent-skill design-decision-model --target cursor …
smanp validate-plan PLAN.yaml
smanp render-plan PLAN.yaml -o brief.html
smanp apply-plan PLAN.yaml OUT.smanp [--force]
```

Example utterance: *“What smanp agent skills can I install for Claude?”* → `smanp list-agent-skills --target claude`.

## 7. Worked examples (axis mapping)

### Car Purchase BCR

- model_form: `hierarchy`
- feedback: `none`
- merits: `bcr`
- mode: `v1`
- judgments: `pairwise` (ratings override for strategic merit weights)
- formula: SMAnp invert-and-sum (named; commensurability note required)
- pattern: `bcr-v1` (practiced; evidence create-brief)

### Big Burger

- model_form: `dense_network` (682 / 992 ≈ 0.69 off-diagonal density)
- feedback: `alternative` (alts influence non-alt clusters)
- merits: `none`
- mode: unused (single net); default `v1`
- judgments: `pairwise` with load caution
- pattern: `influence-network` (practiced; evidence create-brief + connections JSON)

## 8. Literature posture

Sources from IJAHP, SuperDecisions, Creative Decisions Foundation, Saaty/ISAHP, and Wijnmalen’s BOCR notes are reviewed in `design/periphery/literature-review.md`. Agents must not treat the queue or memo as doctrine. Promotion into Core/Patterns requires human judgment and evidence links. This document was revised after that review pass (short ladder + feedback modifier).

## 9. Evolution

- Append periphery freely.
- Reinforce → promote pattern status in `index.yaml` or fold into Core.
- Deprecate with status `deprecated`; keep files as anti-pattern memory (`tree`, `simple-hierarchy`, `complex-hierarchy`, `alt-feedback` as pattern ids).
- New judgment methods appear via `smanp methods` / builtins, then `judgment-methods.md` + schema enum.

## 10. Open questions

- Full SuperDecisions BOCR formula variants vs SMAnp synthesizer surface (contested; name the formula).
- Richer v2 pedagogy and exemplars for subnet feedback.
- Optional later schema block for judgment payloads.
- Keeping third-party skill layouts (Cursor/Claude/ChatGPT) current as host conventions change (`catalog.yaml` versioning).

## Non-goals

Desktop skill-store UI; auto maturity scoring; applying judgments from the first plan slice; treating HTML as the sole source of truth; four free scientific structure enums as the user-facing label.
