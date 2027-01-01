# First-party prioritizers

Each calculation lives in `src/methods/`. Pairwise and simplified pairwise build a Saaty matrix and take the principal eigenvector. Direct and ratings normalize the entered scores. Ranking uses rank sums. Ranking with ties averages the occupied levels.

SMAnp ships this package as an official release. Decisions store the exact reference and never embed the source. Bare IDs such as `pairwise` remain valid through aliases.

```sh
smanp plugin build official/methods
```
