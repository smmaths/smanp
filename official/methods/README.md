# First-party prioritizers

Each calculation lives in `src/methods/`. Pairwise and simplified pairwise build a Saaty matrix and take the principal eigenvector. Direct and ratings normalize the entered scores. Ranking uses rank sums. Ranking with ties averages the occupied levels.

The running application still uses the historical bare IDs. This package is the public-SDK implementation used by the first-party contract tests. Desktop editors and surveys remain on the current host path until that migration is complete.

```sh
smanp plugin build official/methods
```
