# Testing agentic ANP design guidance

Internal playbook for **exercising** the suggest → confirm → build → (optional) data/synthesis path. This is not agent Core guidance and not end-user documentation. Product guidance changes live elsewhere (e.g. playbook, skill, or a suggestions list derived from a test run).

## Purpose

Validate that an agent can:

1. Read Setup **context documents** (one or many) and propose a structure.  
2. Emit `plan.yaml` + HTML brief for human review.  
3. Accept chat-driven structural edits and re-render.  
4. Apply the confirmed plan to a `.smanp` package.  
5. Optionally enter or copy judgments and synthesize.  
6. Optionally compare scores to a known reference package when the confirmed structure matches that reference.

## Reference exercise (hamburger market share)

Working folder: [`examples/big-burger-guidance-test/`](../examples/big-burger-guidance-test/).

| Artifact | Role |
| --- | --- |
| `decision-context.md` | Sample Setup context (one file for convenience; real Setup may have several) |
| `suggested.plan.yaml` / `suggested.brief.html` | Agent suggestion |
| `human-review.md` | Record of reviewer chat-style edits |
| `confirmed.plan.yaml` / `confirmed.brief.html` | After edits |
| `BigBurger-guided.smanp` | Applied package (may be densified / judgment-filled in a full run) |
| `synthesis-comparison.json` / `RESULTS.md` | Optional numeric check vs a reference |
| `guidance-suggestions.md` | **General** product/guidance improvements found during a run — not steps of this test |

**Meaningful score baseline:** `examples/BigBurger-v2.smanp` (has judgments). Structure-only `examples/BigBurger.smanp` synthesizes to equal thirds and is not a numeric baseline.

Classic structure aids: `agent-instructions/create-big-burger.md`, `agent-instructions/big-burger-connections.json`.

## Procedure

### 1. Context

Provide one or more Setup-style markdown documents describing the decision, high-level factor themes, view points, and constraints (e.g. network vs BOCR). Do not paste a full classic node/edge table unless the test is “rebuild known exemplar.”

### 2. Suggest

Agent follows design Core / skill protocol:

- Read all context documents and pointed attachments.  
- Write `plan.yaml` (axes, influence sketch, proposed clusters/nodes, view points).  
- `smanp validate-plan` → `smanp render-plan … -o brief.html`.  
- Stop; do not apply.

Expect starter links only for dense nets; full wiring may be deferred.

### 3. Human review (chat)

Reviewer reads the HTML brief and tells the agent what to change (drop/rename nodes, axes, view points). Agent edits `plan.yaml` and re-renders. Do not require HTML node-delete controls.

Record the review notes in the test folder for the run.

### 4. Apply

```bash
smanp apply-plan CONFIRMED.yaml OUT.smanp --force
```

If the confirmed structure should match a classic dense exemplar, densify afterward from an attached edge list (or equivalent CLI), then verify comparison count.

### 5. Data + synthesize (optional)

Only if the test includes scores:

- Elicit judgments, backfill from a supermatrix, or **remap-copy** from a reference `.smanp` when node/comparison labels match.  
- `smanp synthesize` (and named synthesizers such as Default only if present).  
- Do not treat the ranking as elicited preference while comparisons are missing or still at defaults. Uniform scores (1/N) can be a real symmetric result once judgments exist. Unequal scores on an empty, partial link list are an artifact of which edges were drawn.

### 6. Compare (optional)

When the guided package was intentionally aligned to a reference:

- Compare Standard / Default-only (or other) scores.  
- Explain matches (same structure + same judgments) vs expected divergences (kept elaborations, thin wiring, invented judgments).

### 7. Capture product lessons

Append or refresh a **general** suggestions list (no test-procedure steps). Feed accepted items into Core / skill / schema in a separate change.

## Non-goals of this document

- Teaching agents how to model decisions in production.  
- Requiring Big Burger (or any exemplar) inside Core playbooks.  
- Treating HTML as the place to delete structure.  
- Putting judgment payloads in `plan.yaml`.
