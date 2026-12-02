# Vocabulary (Saint Martin ANP)

## Stages

Setup → Structure → Data → Synthesis → Analysis → Reports.

## Influence wording

Pose **influences** or **influenced by** consistently across the whole model. Mixed direction invalidates comparison sets. AHP tutorials sometimes say “importance”; ANP control/decision nets use **influence** — pick one wording per model.

## Inner vs outer dependence

- **Outer:** elements of one cluster influence elements of another.
- **Inner:** elements within the same cluster influence each other.
Record these in the influence sketch when the model is a network.

## Clusters and nodes

Clusters group similar elements. Links are between **nodes**; clusters link when their nodes link. Cluster comparison weights later can erase intended dependence if set carelessly.

## Alternatives

Root network has a built-in Alternatives cluster. In **v1 control** networks, decision alternatives live in **leaf** subnetworks only.

## View points

Named perspectives for judgments. Synthesizers can weight or select them.

## Subnetworks

- **v1:** child network under a **host node**; host may be inverted (red) for formulas.
- **v2:** child network on a **node→cluster connection**; more general (e.g. feedback among subnets). Product feature; classic SuperDecisions pedagogy is node-hosted.

See `subnet-modes.md` and `docs/v1-formula-synthesis.md`.

## Synthesizers

Named synthesis recipes (combine view points, limit method, optional v1 formula). Standard is locked.

## Judgments / local priority

Method ids: `pairwise`, `simplified`, `direct`, `ratings`, `ranking`, `ranking-ties` (`smanp methods`). See `judgment-methods.md` for classical vs product elicitation.
