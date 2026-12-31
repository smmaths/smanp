# Convert a model between subnetwork modes

In **Structure**, choose the other mode in the **Subnetworks** menu. If
the model has subnetworks, SMAnp previews a separate model using the current
state, including unsaved edits. Read the approximation report, choose **Save
new model…**, and give the copy a new filename. The original stays open.
Cancel at either dialog to leave the model and files untouched. Open the new
file separately to compare results.

Models without subnetworks can still switch modes in place.

## Command line and Python

```sh
smanp set-mode examples/CarPurchase-BCR.smanp v2 --output purchase-v2.smanp
smanp set-mode purchase-v2.smanp v1 --output purchase-roundtrip.smanp
```

The CLI reads the saved model and prints the new path and approximations as
JSON. With subnetworks, changing mode requires a separate output file.
The desktop, CLI and Python conversion writer refuse existing filenames.

```python
from smanp.library import DecisionAPI

source = DecisionAPI()
source.open("examples/CarPurchase-BCR.smanp")
copy = source.convert_subnetwork_mode("v2")
print(copy.approximations)
for syn in source.list_synthesizers():
    print(syn.name, source.synthesize(syn.id)["scores"])
    print(syn.name, copy.api.synthesize(syn.id)["scores"])
copy.save_new("purchase-comparison.smanp")
```

## How v1 formulas become v2 combiners

Each v1 host gets a connection to the matching alternatives in its control
network. Each connection owns one child. The control retains its original
matrix for computing host weights. Generated destinations and outputs do
not participate in those weights.

The **Synthesis outputs** cluster contains one output node per synthesizer.
Each one uses the host weights and child priorities **after** the selected
view points have been combined in each network. Feeding each view point
through the parent first can give a different result. The output node
remains part of the formula even for a baseline that disables optional
matrix interpreters and combiners.

| Original formula | Output node |
|---|---|
| None or additive | Trivial combiner with a weighted sum |
| Multiplicative | Product of scores raised to their host weights |
| Custom | Custom combiner with the original raw, multiply or power binding |

For example, the custom expression `Benefits + Costs + Risks` adds three
bound inputs. The binder applies inversion once. See the
[binding rules](v1-formula-synthesis.md) for signed, reciprocal and
probabilistic inversion. Custom output combiners receive `inputs`, `raw`
and `weights` for each alternative.

Judgments, view point weights and output combiners remain editable.
Adding, renaming or removing alternatives updates the generated links and
the leaves together. Supply judgments for new alternatives in each leaf.
To change the generated branch structure, edit the v1 model and convert again. Reversing an unmodified conversion removes
the generated nodes and links and recovers the v1 formulas using current
judgments. The report flags local output edits that the shared v1 formula
cannot retain.

Converted v2 models with output nodes use package version 3. Older clients
cannot open them. Ordinary models still save in version 2. Export new
[participant surveys](participant-surveys.md) for the converted structure.

## Review a native v2 to v1 conversion

A v2 child can prioritize any connected destination subset. A v1 child
scores the decision alternatives. The converter preserves the branches
and uses the following structural approximations. It does not optimize
the model to reproduce a single set of scores.

- A source with one branch becomes its host. Ordinary comparisons against
  alternatives move into separate leaves with their judgments.
- Multiple branches from the same source get distinct hosts. The split
  uses relative cluster priorities when available and equal weights otherwise.
- For intermediate destinations the original local comparison or its equal
  default replaces the child feed. Check those judgments, any reset cluster
  weights and any alternative feedback now represented by control nodes.
- Check leaves whose options differ from the decision alternatives. Missing
  comparisons can leave an alternative with no weight. Review inversion and
  the additive formula before relying on ranks.

The report identifies the affected connections. Compare all synthesizers
and view points before adopting the copy.
