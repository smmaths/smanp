# Inverse cost and priority shortlist

Open [method.py](src/inverse_cost/method.py) to see the input declaration, the shared exponent setting and the formula in `InverseCost.prioritize`. Open [analysis.py](src/inverse_cost/analysis.py) for the threshold option and the selection rule in `Shortlist.run`. [ui.py](src/inverse_cost/ui.py) contains the desktop editor. Only that file needs Qt.

## Reproduce a calculation

From the copied example directory, run the following in Python. Both options have the same display name to show how IDs keep the results distinct.

```python
import sys
sys.path.insert(0, "src")
from inverse_cost.analysis import Shortlist
from inverse_cost.method import InverseCost
from smanp.plugin import AnalysisContext, calculate, run_analysis
from smanp.plugin.testing import assert_priorities, comparison

pair = comparison({"a": "Same name", "b": "Same name"})
costs = {"b": 4, "a": 2}
result = calculate(InverseCost(), costs, pair)
assert_priorities(result, {"a": 2/3, "b": 1/3})

context = AnalysisContext(pair, result)
print(run_analysis(Shortlist(), context))
# {'minimum': 0.5, 'selected': ['a']}
```

1. SMAnp matches the cost keys to the ordered IDs `a` and `b`. The `Numbers(above=0)` descriptor checks that both costs are positive and finite. Zero would make the reciprocal undefined.
2. The default exponent is 1. The method computes each raw weight as `(1 / cost) ** exponent`. The raw weights are 1/2 and 1/4.
3. SMAnp verifies the output IDs and weights, then divides each weight by their sum, 3/4. The resulting shares are 2/3 and 1/3.
4. The analysis keeps every ID whose share meets or exceeds 0.5, in comparison order. Only `a` qualifies.

Try `settings={"exponent": 2}` in `calculate`. Squaring the reciprocals changes the shares to 4/5 and 1/5. With equal costs the method emits a diagnostic and both options meet the default threshold. Missing judgments yield labeled equal weights. The analysis requires a complete judgment so missing data cannot look like a tie.

Run `smanp plugin build .` to create an archive. See the [SDK guide](https://github.com/smmaths/smanp/blob/main/docs/plugin-sdk.md).
