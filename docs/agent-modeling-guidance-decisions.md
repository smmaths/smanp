# Agent modeling guidance — decisions

Status: accepted (working agreements for implementation)  
Date: 2026-04-02  
Context: Enable AI agents to suggest ANP structures and analyses sanely, then execute an approved plan in Saint Martin ANP.

## Goals

- Agents propose a **decision framework** (structure + defaults) with rationale, not only rebuild known tutorials.
- Guidance **evolves**: stable core, patterns that earn maturity, periphery that stays out of default context until reinforced.
- Agent **output** is reviewable by humans and **executable** against a `.smanp` package.

## Knowledge corpus (how guidance lives and grows)

**Substrate:** versioned markdown (and related files) in the SMAnp git repo. Diffable, reviewable, linkable to exemplars. App bundling / `smanp agent-guidance` come later as access layers over the same pack.

**Maturity rings** (asymmetric edit rights):

| Ring | Validity | Agent load | Change rule |
| --- | --- | --- | --- |
| **Core** | High by editorial fiat | Always | Rare, deliberate edits (ADR-like) |
| **Patterns** | `draft` → `practiced` → `canonical` (also `deprecated`) | Default: `practiced` + `canonical`; `draft` only if asked or nothing else fits | Promote when reinforced by exemplars / successful use |
| **Periphery** | Low until promoted | Not in default context | Cheap to append (case notes, rejected proposals, anti-patterns); promote into a pattern or fold a sentence into Core when reinforced |

**Validity** is evidence + repetition + human promote (links to exemplars / decisions), not an automatic ML score.

**Access layers (pipes, not brains):**

- Cursor skill/rule: thin loader that respects maturity filters.
- Later: `smanp agent-guidance …` serving the same pack filtered by status.
- Report templates may *consume* a per-decision brief; they are not the knowledge base.

**Existing rebuild briefs** (`agent-instructions/create-*.md`) remain **execution exemplars** (phase 3 / evidence), not the design playbook.

## Agent output (what a suggestion looks like)

Two products that must stay in sync:

| Layer | Role | Format |
| --- | --- | --- |
| **Plan (canonical)** | What to build; schema-backed | `plan.yaml` (or JSON) |
| **Brief (view)** | Human review, discussion, selective includes | `brief.html` **generated from** the plan (optional `brief.md` for git-native prose) |
| **Build** | Apply approved plan to a package | CLI / `DecisionAPI` driven by the plan file |

HTML is the preferred **presentation** surface (expand/collapse, checkboxes for view points / attachments, status chips). It is **not** the sole source of truth for execution. Prefer static HTML with embedded plan JSON (or a sibling `plan.yaml`) so toggles export an edited plan for build.

### Brief / plan content (required sections)

1. **Overall decision framework and rationale** for choosing it (including `pattern_id` when tied to the catalog, and alternatives considered / rejected).
2. **Framework details with discussion** of choices (mode, alternatives, clusters/nodes/links/subnets, invert, synthesizer intent, judgment-method hints; prose hangs off structured nodes).
3. **Default view points** people may opt out of (`include_by_default`, role/description).
4. **Attachments** to apply or gather (`title`, `role`, `source` path/url/`todo`, `owner` model/alt/vp, `required`).

### Interaction model

**Suggest → confirm → build.** Agents do not mutate the package until the plan is reviewed (HTML toggles / edited YAML). Then execute with `smanp apply-plan` from the confirmed plan file.

Build order (typical): init/open → Setup (context, alts, selected view points) → Structure → optional synthesizer stub → attachment checklist (copy known files; leave `todo`s listed) → stop before judgments unless the plan explicitly includes them.

## Non-goals (for this track)

- Auto-scoring pattern validity from chat frequency or embeddings alone.
- Putting provisional periphery into every agent context by default.
- Shipping the corpus inside the app binary before the promotion ritual exists.
- Using interactive HTML as the only artifact agents edit.

## Implementation status

Implemented in-tree:

- Corpus: [`agent-instructions/design/`](../agent-instructions/design/) (also packaged under `smanp/resources/design/`)
- Narrative/spec sibling: [`docs/agentic-anp-design-guidance.md`](agentic-anp-design-guidance.md)
- CLI: `validate-plan`, `render-plan`, `apply-plan`, `list-agent-skills`, `show-agent-skill`, `install-agent-skill`, `uninstall-agent-skill`

## Revised after literature review (2026-04-02)

Periphery memo: [`agent-instructions/design/periphery/literature-review.md`](../agent-instructions/design/periphery/literature-review.md).

Structure utterance is a **short ladder** (`hierarchy` → `sparse_network` → `dense_network`) with a **feedback modifier** (`none` | `alternative` | `general`), not a six-rung total order and not four free scientific fields. Agents follow one script with defaults (hierarchy, feedback none, merits none, v1, pairwise). Influence sketch before links; BCR/BOCR plans name the synthesis formula.
