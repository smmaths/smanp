# Updating limit matrix calculations

In this application I want to add a two new concepts that has never been available to ANP decision modelers before and also make use of inverting for v2 subetworks.  The new concepts are an "interpretter" and a "combiner".  I will describe them separately and then their consequences

# Interpretters
The idea is to allow any node we want to put it in, and also for the network itself if desired, to have a "value interpretter", with is simply a one parameter lambda.  If that lambda is present, we have a new way to synthesize.    We can no longer use the standard limit matrix.  Instead what would have to happen is, we could do one level of matrix multiplication, then on each column that result we would apply the interpretter on each element (probably using a vectorized approach for speed).

## Why create interpretters
* This allows for us to have "cut-off" nodes.  Where, if the score is too low, the value coming through there is zero.
* It allows for ANP to be like a neural network, with an activation function.
* It allows for more subtle means of feeding forward.

## How it works
* Limit matrix is no longer calculated the same way if one of these is present on a node
* Instead, we have to calculate one feed-forward step at a time and then apply any interpretters to the coluns.
* Remember to renormalize the column so that whatever it added to before the interpretter it still adds to the number.
* If a network level interpretter is there, we would apply it to the global priority vector before using that for synthesis.

# Combiners
This idea is similar to interpretters, except they only exist on a node.  They are the rule for how to combine the results underneath.  The default is the "matrix multiplication way" (scale and add the numbers).  There should be 3 kinds of combiners:
* Null/NoneType/Trivial: means use the matrix multiplication idea through this node.
* Multiplicative: means use the multiplicative formula (score ^ weight multiplied together).  Remember to apply the inverting process before doing this, if that node is inverted.
* Custom: a formula to use, similar in definition to the v1 subnetwork formula definitions.

## Why create combiners
* For v2 subnetworks, we cannot replicate the v1 subnetwork formulas without it.
* It allows us to create new ways of synthesizing.
* It will be fun to explore

## How it works
* If any node has a non-Trivial conbiner, we need to use different method for calculating the next step of the limit matrix.  Instead of using pure matrix multiplication we instead synthesize the next matrix step column by column.
* If a column have a trivial combiner, do the normal matrix multiplication rule on that column, except we need to invert the values coming from any inverted nodes using the correct formula.
* If a column has combiner type Multiplicative we do the product of the score**weight
* Otherwise follow the formula, using same ideas as the v1 formula method.  That means we need the same parameters about weight binding and inverting.  I am not sure if we should have those per node (weight binding and inverting method) or model level. 

# Inverting
Inverting is not used when there are v2 subnetworks at the moment.  This will have to change.  The above behavior describing how inverting works is only valid for the case of v2 subnetworks.  In v1 subnetworks, the inverting is used in the subnetwork feed-forward process, and thus already taken into account.  In v2 subnetworks, inverting happens before the combiner is applied.

## Inverting in v1 subnetwork limit matrix calculations
Is ignored, since inverting is accounted for in subnetwork synthesis

## Inverting in v2 subnetwork limit matrix calculations
Is used and changes the limit matrix calculation from the standard limit matrix methods.  The way it works now is if there are any inverted nodes we:
1. Use the combiner idea from above, but before combining, we apply the inversion rule to the column for that node, and feed those inverted values into the combiner
2. Then we apply normalize the column to add to 1
3. Then we apply the interpretter, if it is not None.
4. Then we normalize again.
5. That is how we get the column for that node in the next step of the limit matrix.

# Resolved decisions

## Feed-forward step
* Let `M` be the scaled supermatrix and `L_0 = M`. The column of node `j` in the next step combines the columns `L_t[:,k]` of its inputs `k` (the "scores") using the weights `M[k,j]`.
* Trivial combiner: `L_{t+1}[:,j] = Σ_k M[k,j] · L_t[:,k]` (ordinary matrix multiplication for that column).
* Multiplicative combiner: `L_{t+1}[i,j] = Π_k L_t[i,k] ** M[k,j]`. Only **structural** zeros are skipped: row `i` is skipped for input `k` when the unscaled supermatrix has no connection from `k` to `i`. A **judged** 0 (connected, but scored 0) is kept, so it makes the product 0. That is what lets a criterion veto.
* Sink columns (all zeros, such as alternatives in a hierarchy) are treated as identity during the iteration, the same idea as pyanp `limit_sinks`, so priority does not drain away.
* Custom combiner: evaluate the formula over the bound input values, as in v1.
* Per column, the order is: invert inputs, then combine, normalize, apply the interpreter, and normalize again.
* If a network has no interpreters, non-trivial combiners, or (in v2) inverted nodes, keep using the existing pyanp limit methods unchanged.

## Convergence
* Iterate until the change between steps falls below a tolerance, with a maximum number of steps.
* If the iteration is cycling, average over the cycle (Cesàro) and show a warning.

## Interpreters
* A node's interpreter acts on that node's **column**: it is applied to every entry of the node's own priority vector.
* A network-level interpreter works on the **whole vector**: `x` is the global priority vector (numpy) for all nodes, and it returns a vector, which is then renormalized. Alternative scores are read from that vector afterwards.
* If an interpreter zeros out a whole column, the column stays all zeros (its priority is dropped, like a sink).
* Interpreter and custom-combiner code is full Python (trusted files only).

## Reviewing decision code

Opening a model may run Python during the first calculation. To inspect a saved file first, [export it for static review](plugin-review.md). In the desktop review prompt, choose **Show Details** to inspect pending source, locations and digests. Use **Approve all** only if you trust everything listed. Code can access files and services with your account permissions. **Cancel** keeps the previous decision or code revision active.

Approval is local to your account and the decision path. Moving a model, saving a copy or changing source can prompt another review. Unsaved models use temporary approvals. For an official plugin missing from your installation, update SMAnp to a release that includes the required version. Saved results cannot replace that release.

The CLI exits with status 1 and writes JSON to standard error when review is required (`plugin_untrusted`) or the installation needs an update (`smanp_update_required`). Open the model in the desktop to review it. Python callers can catch `smanp.storage.GateError` and inspect `exc.payload`. For static inventory without opening a model, use `smanp.storage.inspect_package(path)`.

Plugin-bearing files use schema 4. Save embeds redistributable independent releases and stores official references only. If this installation lacks a required official release, update SMAnp. When an independent plugin cannot run, matching saved priorities may be reused only with `--use-saved-priorities`.

## Interpreter context
These variables are defined before an interpreter is invoked, and the code can use them:
* `unscaled_supermatrix`, `scaled_supermatrix`, `limit_matrix` (numpy arrays). These are the matrices for the current evaluation: once for average-then-limit, and once per view point for limit-then-average.
* `names` (node names in row and column order), `idx` (a dict from name to index), and `alts` (the indices of the alternatives).
* Node interpreters also get `L` (the current step matrix) and `node` (their own node name). They receive `x` as that node's column.
* `math` and `np`.

## Interpreter and combiner code forms
* A single expression in `x`, for example `x if x >= 0.05 else 0`, or `np.where(x >= 0.05, x, 0)` to work on the whole array.
* Or a full function definition, for rules too long for one expression:

```python
def interpret(x):
    s = idx["Safety"]
    out = x.copy()
    for i in alts:
        if unscaled_supermatrix[i, s] == 0:
            out[i] = 0
    return out
```

  Custom combiners use `def combine(inputs, raw, weights)` in the same way.
* An optional model-level helper code block, run once, defines functions and constants that every interpreter and combiner can use.
* Custom-combiner variables: `inputs` holds the bound values per input node, `raw` holds the scores before weighting and inversion, `weights` holds `M[k,j]`, and each input node name (converted to an identifier) is also defined as a variable.

## Inverting
* Inversion is a flag on any node: `Node.is_inverted`.
* An inverted node `k` has its column `L_t[:,k]` inverted, using the invert mode and binding, before it goes into the combiner of every column that uses it.
* With normal inversion, negative values are shifted and normalized only over the rows that were nonzero before inversion. Unconnected entries stay 0.
* Migration: when a file loads, each v1 host node takes the old `Network.is_inverted` value from its child network. `Network.is_inverted` is no longer written.
* Display: a node that has a subnetwork shows the red dot. In v1 that means the node hosts a subnetwork; in v2 it means any of its outgoing connections has one. A node with no subnetwork shows a subtle red outline.
* Inversion inside limit-matrix calculations applies only in v2. In v1, inversion is still handled by formula synthesis.

## v2 subnetwork feed
* Synthesize the child network on a connection (source node → destination cluster). Its global priorities for the nodes matching the destination cluster's nodes, renormalized, replace that connection's local priority vector in the parent's unscaled supermatrix.
* Apply this recursively, iterating where subnetworks form feedback loops.

## Where settings live
* Interpreters and combiners are defined on the model's nodes and networks. Each synthesizer can turn them off, so Compare can show results with and without them.
* Weight binding and invert mode have a default at synthesizer or model level, with an optional override on each node.
* Interpreters and combiners are available in any network: models with no subnetworks, v1 leaf networks, and v2.

# Worked example: the murder house problem

## The problem
Take a home purchase model with a Goal node, 20 criteria nodes, and 10 houses. Each criterion gets about 5% of the weight. One house is perfect on 19 criteria but scores 0 on Safety, because there is a murder a week on its block. Standard ANP synthesis is compensatory, so that house still collects about 95% of the available weight and looks excellent. No sensible buyer would agree. Safety is a **non-compensatory** criterion: a failing score should veto the house, not just cost it 5%.

## Test model
* `examples/HomePurchase-MurderHouse.smanp`: a hierarchy of Goal → 20 criteria → 10 houses.
* Houses are scored with ratings or direct scores, so the murder house can have a true 0 on Safety. Pairwise comparisons cannot produce an exact 0.
* The murder house is ideal on the other 19 criteria. The other houses have realistic, mixed scores, and one strong "honest" house should win once the murder house is removed.
* One synthesizer per solution, plus a Standard baseline. With `use_structures` turned off, all of them should reproduce the problem.

## Solutions to try and verify
1. **Network-level veto interpreter.** A network interpreter reads `unscaled_supermatrix` to see each house's local score on Safety, and sets the global priority of any house that scored 0 to zero (see the `def interpret` example above). Expected result: the murder house ends at 0.
2. **Cut-off interpreter on the Safety node (negative control).** It sets any value below 0.05 in Safety's column to 0. Expected result: **it does not remove the murder house.** Safety's column already gives that house 0, so cutting it changes nothing, and the house keeps its weight from the other 19 criteria. A node interpreter changes only what that node passes on, not how the parent combines it. The test asserts this outcome, and the article explains it.
3. **Innovative methods** (both are combiners on the Goal node, where the criteria are combined):
   * **3a. Multiplicative Goal combiner.** Each criterion's score raised to its weight, multiplied together. A judged 0 on Safety makes the product 0, which only works because structural zeros are distinguished from judged zeros. Expected result: the murder house ends at 0, and the ordering of the other houses is close to standard multiplicative ANP.
   * **3b. Gated custom Goal combiner.** The usual weighted sum, multiplied by a smooth gate on the raw Safety score, for example `sum(inputs.values()) / (1 + math.exp(-(raw["Safety"] - 0.05) / 0.01))`. This stays compensatory for houses that are reasonably safe and applies a soft veto as Safety approaches 0. Expected result: the murder house is near 0. Houses comfortably above the threshold keep almost the same scores as in the Standard synthesizer.

## What the tests verify
* The baseline ranks the murder house first (or near the top), which shows the problem exists.
* Solutions 1, 3a, and 3b put the murder house last, at or near 0.
* Solution 2 leaves the murder house's rank unchanged from the baseline.
* For 1 and 3b, the ranking of the other houses matches the baseline after the murder house is removed.