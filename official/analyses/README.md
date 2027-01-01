# First-party analyses

Each analysis lives in `src/analyses/`. The modules read a host session: the scaled supermatrix, node order, and synthesis. They never change the decision.

SMAnp ships this package as an official release. Bare IDs such as `structure_summary` remain valid through aliases.

```sh
smanp plugin build official/analyses
```
