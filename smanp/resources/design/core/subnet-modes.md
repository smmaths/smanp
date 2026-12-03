# Subnetwork modes: v1 vs v2

| | **v1** (node-attached) | **v2** (connection-attached) |
| --- | --- | --- |
| Familiarity | Classic SuperDecisions / literature; Car Purchase BCR | Newer SMAnp default for new models; less published pedagogy |
| Attachment | Child under a **host node** | Child on a **node→cluster connection** |
| Alternatives | Leaf-only on v1 control nets | Per-connection semantics |
| Formulas / invert | Host invert + formula synthesizer | Inversion in the limit matrix; interpreters and combiners; child feeds replace connection locals |
| Generality | Cannot express some nested feedback | **More general** — e.g. **feedback of subnetworks** v1 cannot represent |

## Defaults

- Default **v1**. Classic SuperDecisions pedagogy is node-hosted; v2 is a **product** axis with little published tutorial coverage.
- The chosen mode is stored on the package. It is the rule for subnetworks added later, including when this decision has none yet. It is not a cosmetic label.
- If there are no subnets now, keep **v1** unless the user wants **v2** as that future rule. Do not spend the brief arguing the choice.
- Prefer **v1** for tutorial BCR/BOCR, shared leaf alternatives, formula+invert synthesis.
- Prefer **v2** only when connection-local prioritization or **subnet-level feedback/nesting** is required; educate in the brief.
- Never silently change mode; record rejected mode in `rejected_alternatives`.
