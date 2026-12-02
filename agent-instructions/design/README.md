# Agent design guidance corpus

Maturity-ring knowledge for AI agents that **suggest** ANP structures (then humans confirm, then agents build).

Decisions: [docs/agent-modeling-guidance-decisions.md](../../docs/agent-modeling-guidance-decisions.md)  
Full write-up: [docs/agentic-anp-design-guidance.md](../../docs/agentic-anp-design-guidance.md)  
Literature review (periphery): [periphery/literature-review.md](periphery/literature-review.md)

## Rings

| Ring | Load | Change |
| --- | --- | --- |
| **Core** (`core/`) | Always | Rare, deliberate |
| **Patterns** (`patterns/` + `index.yaml`) | `practiced` + `canonical` by default; `draft` only if asked | Promote with evidence |
| **Periphery** (`periphery/`) | Never by default | Cheap append |

## Suggestion script (defaults; step up with a reason)

1. `model_form` — hierarchy → sparse_network → dense_network  
2. `feedback` — none | alternative | general (modifier; hierarchy requires none)  
3. `control_merits` — none / bcr / bocr  
4. `subnetwork_mode` — v1 / v2  
5. Judgment-method defaults  
6. Pattern id → fill `plan.yaml` (with influence sketch) → `smanp render-plan` → human reviews HTML → `smanp apply-plan`

## Install skills

```bash
smanp list-agent-skills
smanp list-agent-skills --target cursor
smanp install-agent-skill design-decision-model --target cursor
```
