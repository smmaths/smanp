# Rank-Order Centroid

Open [src/roc/method.py](src/roc/method.py) for the formula in `RankOrderCentroid.prioritize`. The payload is a strict order of option IDs, best first. [src/roc/ui.py](src/roc/ui.py) is the desktop editor.

For A, B, C the weights are (11, 5, 2)/18. SMAnp checks the order and normalizes the returned weights.

```sh
smanp plugin build examples/roc
smanp plugin inspect examples/roc
```
