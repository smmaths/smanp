# Literature review — agentic design guidance

**Status:** periphery — evidence for human promotion into Core/Patterns.  
**Date:** 2026-04-02  
**Scope:** Validate claims in the first design corpus against queued ANP sources plus Wijnmalen on BOCR.  
**Not** default agent context.

Sources read for this pass:

| Source | Role |
| --- | --- |
| Saaty — *Fundamentals of the Analytic Network Process* (ISAHP 1999) | Hierarchy as special case; control; inner/outer dependence; BOCR outline |
| Saaty / SuperDecisions — *Decision Making in Complex Environments* (v28 man02) | Complex BOCR / strategic criteria framing |
| SuperDecisions v28 — Complex Decision Models (man04); Introduction to the ANP (man05) | Cluster-first build; single-net vs BCR Car Purchase |
| Rokou / CDF — Super Decisions workshop (ISAHP 2018) | Influence wording; ratings; BOCR formulas |
| Mu, Cooper & Peasley (2020) via IJAHP interview appendix | ANP reporting / validity checklist |
| Cooper — *Achieving the desired level of dependency in ANP* (IJAHP) | Cluster weights can erase dependence |
| Wijnmalen — notes on meaningful BOCR results | Contested multiplicative / additive synthesis |

Queue pointer: [literature-review-queue.md](literature-review-queue.md).

## Claim-by-claim verdicts

| Current Core / guidance claim | Source | Verdict | Change |
| --- | --- | --- | --- |
| Six ordered rungs: tree → simple_hierarchy → complex_hierarchy → sparse_network → dense_network → alt_feedback | Saaty 1999: AHP is ANP with independence; inner vs outer dependence and feedback are separate facts | **revise** | Short ladder utterance: `hierarchy` → `sparse_network` → `dense_network`. Feedback is a **modifier**, not a higher rung. |
| Alternative feedback is “above” density | Saaty: feedback can exist in sparse or dense nets | **revise** | Field `feedback`: `none` \| `alternative` \| `general`; hierarchy requires `none`. |
| Prefer simplest structure that fits | Saaty outline; SuperDecisions cluster-first | **keep** | Keep as agent script default (hierarchy, then step up with reason). |
| Consistent “influences / influenced by” wording | Saaty; SuperDecisions man04; Rokou | **keep** | Vocabulary + playbook. |
| Influence table / sketch before wiring links | Saaty three-column influence table | **revise** (was missing) | Playbook step + optional `influence_sketch` on plan. |
| BOCR / BCR separate from network density | Saaty control hierarchies; Rokou three-phase | **keep** | Keep `control_merits` axis. |
| One preferred BOCR formula (implied by tutorials) | Rokou: additive, multiplicative, probabilistic; Wijnmalen: formulas can be meaningless without commensurate scales | **contested** | Name formula + commensurability note; do not crown one formula. SMAnp invert-and-sum is an implementation, not doctrine. |
| Strategic merit weights via ratings | Saaty BOCR papers; Rokou ratings of BOCR vs strategic criteria | **keep** | Judgment overrides / judgment-methods.md. |
| Ratings when many alts / absolute intensities | Rokou ratings workshop | **keep** | Clarify independence / ideal / pair-explosion conditions. |
| Pairwise, simplified, direct, ratings, ranking, ranking-ties as peer classical methods | Rokou (pairwise vs ratings); SMAnp builtins | **revise** | Classical: pairwise, direct, ratings. Product elicitation: simplified, ranking, ranking-ties. |
| Mu–Cooper “spirit” (factor defs, influence sketch, example questions) | Mu–Cooper checklist (IJAHP appendix) | **revise** | Expand design-time bar; leave consistency / limit matrix / sensitivity as reporting/analysis. |
| Cluster comparisons matter for intended dependence | Cooper IJAHP | **revise** (was thin) | Playbook warning; analysis-map note. |
| v2 connection-attached subnets as literature default | SuperDecisions = node-hosted (v1-like) | **product-only** | Prefer v1 unless connection-local / subnet-feedback need is stated; keep v2 draft. |
| Big Burger = `sparse_network` | create-brief + connections JSON (682 / 992 ≈ 0.69) | **revise** | `dense_network` + `feedback: alternative` (alts influence non-alts). |
| Car Purchase BCR = complex hierarchy + v1 leaf hosts | SuperDecisions man05 / create-car-purchase-bcr | **keep** (relabel) | `model_form: hierarchy`, `feedback: none`, `control_merits: bcr`, `subnetwork_mode: v1`. |

## Promotion policy (unchanged)

- Do not paste this memo or the queue into Core.
- Promote only with evidence links (exemplars or decisions).
- Practiced patterns remain Big Burger (`influence-network`) and Car Purchase (`bcr-v1`) until new exemplars exist.

## Open after this pass

- Full SuperDecisions BOCR formula variants vs SMAnp synthesizer surface (still contested).
- v2 pedagogy / exemplar for subnet feedback.
- Optional later judgment-payload schema.
