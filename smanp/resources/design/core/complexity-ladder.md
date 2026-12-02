# Model form ladder (agent–user utterance)

Prefer the **lowest** form that captures stated influences. Step up only with a stated reason. Feedback is a **modifier** on this label, not a higher rung.

| Id | Meaning |
| --- | --- |
| `hierarchy` | One-way structure (AHP-like control or criteria levels). No peer dependence among criteria. |
| `sparse_network` | Selected outer and/or inner dependence; most possible links absent. |
| `dense_network` | Richly linked influence among clusters (not “connect everything”). High judgment load. |

## Feedback modifier (`feedback`)

| Id | Meaning |
| --- | --- |
| `none` | No cycles back into criteria/network from alternatives (required for `hierarchy`). |
| `alternative` | Alternatives influence criteria or other non-alternative clusters. |
| `general` | Broader feedback among clusters beyond alternative→criteria. |

Spoken line: “a sparse network” or “a dense network; the alternatives also feed back.”

## Saaty gloss

AHP is the hierarchy case of ANP. Networks add **inner** dependence (within a cluster) and **outer** dependence (between clusters). Feedback is not a density step: a sparse or dense network can have it. Put dependence and influence direction in the **influence sketch**, not as a separate enum chip.

## Defaults (agent script)

Start at `hierarchy` + `feedback: none`. Step to a network only when peer influence is claimed. Mark `dense_network` only when the influence sketch is richly linked. Set `feedback` only when something cycles back.

## Anti-pattern

Fully connected dense nets without rationale. Require influence sketch + comparison-question examples at `sparse_network` and above.
