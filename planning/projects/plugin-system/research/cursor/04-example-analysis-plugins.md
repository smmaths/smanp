# 4. Example analysis plugins

Chosen 2026-12-31. Three analyses fit the prioritizer examples without repeating the built-in analyses: node sensitivity, influence, rank stability, Monte Carlo, cohorts, and structure.

| | Leave-One-Out | MACBETH consistency | Simos ratio sensitivity |
|---|---|---|---|
| Ships in | `examples.leave-one-out`, alone | `examples.macbeth`, with the prioritizer | `examples.simos`, with the prioritizer |
| Applies to | Any synthesizer with two or more view points | Decisions with a complete MACBETH comparison | Decisions with a complete Revised Simos comparison |
| Results UI | Custom heat map in the expanded view | Generated | Generated, with a chart of scores against `z` |
| Teaches | What-if view point sets, subnetwork-aware synthesis, custom results | Reading raw payloads, inconsistency, one-step judgment changes | A numeric judgment the method itself treats as uncertain |

Leave-One-Out is the general analysis. The other two belong with the methods whose judgments are easiest to question: MACBETH words can conflict, and Figueira and Roy say the Simos ratio `z` is usually not sharply known. Rank-Order Centroid needs no special analysis, because the built-in ranking tools already cover an order. AI Markdown Prioritizer already marks stale scores in its editor.

All three are deterministic, so their expected results can be checked by hand or from a fixed fixture.

## Example 1: Leave-One-Out

Shows how much each view point affects the group result by removing one at a time. The built-in cohorts analysis groups view points but doesn't measure their effect on the outcome. This is the same idea Codex proposed. It is easy to verify and needs no special data.

### Options

| Option | Type | Default |
|---|---|---|
| `sort_by` | choice: `max_change`, `name` | `max_change` |

### Calculation

1. Take the synthesizer's view points and weights. Ignore view points with zero weight.
2. Compute baseline scores.
3. For each view point, rerun synthesis without it. The remaining weights keep their proportions.
4. Report the scores, the largest absolute change, the winner, and Kendall's τ against the baseline order.

Synthesis goes through the same path as the Synthesis stage, so combine order, v1 formulas, and v2 subnetworks all apply. With fewer than two weighted view points the analysis is unavailable and says why.

### Known answers

Model: Goal → X, Y, Z with equal view point weights. Ann = (0.60, 0.25, 0.15), Ben = (0.30, 0.40, 0.30), Cy = (0.25, 0.40, 0.35).

| Removed | X | Y | Z | Max change | Winner | τ |
|---|---|---|---|---|---|---|
| None | 0.3833 | 0.3500 | 0.2667 | | X | |
| Ann | 0.2750 | 0.4000 | 0.3250 | 0.1083 | **Y** | −1/3 |
| Cy | 0.4500 | 0.3250 | 0.2250 | 0.0667 | X | 1 |
| Ben | 0.4250 | 0.3250 | 0.2500 | 0.0417 | X | 1 |

### Results UI

The analysis always provides a generated view, which the CLI and reports use. The expanded desktop view is a custom widget: a heat map of view points by alternatives, drawn with the bundled Matplotlib, where selecting a row shows that scenario's ranking.

## Example 2: MACBETH consistency

Answers two questions: which MACBETH judgments conflict, and would the winner change if one difference were judged one category weaker or stronger?

### Options

| Option | Type | Default | Meaning |
|---|---|---|---|
| `comparison` | optional comparison reference, filtered to MACBETH | all | Limit the analysis to one comparison |

### Calculation

1. Collect every complete MACBETH payload for the synthesizer's view points, across all active networks. Count and skip incomplete ones.
2. For each payload, solve the same linear programs the prioritizer uses. Record whether the scale exists.
3. If any payload is inconsistent, report those comparisons and stop the what-if loop for them. An inconsistent comparison has no scores to perturb.
4. Compute baseline alternative scores from the consistent payloads.
5. For each judged pair, move the category one step weaker and one step stronger. A run of categories moves as one judgment, by shifting both ends. Skip a move that would leave the six-category scale, or that would turn a strict preference into equality.
6. Rerun synthesis for each remaining change and record the scores, the largest absolute score change, and whether the winner changed.

Ties for the winner are reported as ties. A cap on the number of scenarios, with a clear message, keeps large models responsive.

### Result

```json
{
  "baseline": {"X": 0.0, "Y": 0.0, "Z": 0.0},
  "winner": "X",
  "scenarios_run": 0,
  "winner_changes": 0,
  "skipped_incomplete": 0,
  "comparisons": [{"comparison": "Goal → Criteria", "view_point": "V", "consistent": true}],
  "changes": [{"judgment": "A over B", "from": ["weak"], "to": ["very weak"], "winner": "X"}]
}
```

The baseline numbers in a real fixture come from the MACBETH prioritizer, not from this sketch. The compact view shows whether every comparison is consistent and which category changes flip the winner. The expanded view adds the full table.

### Known answers

- The three-option MACBETH fixture from the prioritizer example is consistent. The analysis reports that and then runs the one-step changes.
- The inconsistent fixture, A over B extreme and A over C weak, is reported as inconsistent and produces no what-if scores.
- Winner-change rows are filled in after the MACBETH scale is implemented, using the same hierarchy fixture style as the other examples: Goal → criteria → alternatives, with `limit_sinks` so the weighted sum is reproducible.

## Example 3: Simos ratio sensitivity

Figueira and Roy ask the view point for `z`, the ratio of the most important rank to the least important rank, and they note that this ratio is usually not well defined. This analysis shows how the result moves when `z` changes and the cards stay the same.

### Options

| Option | Type | Default | Meaning |
|---|---|---|---|
| `z_values` | list of floats, each > 1 | 2, 4, 6, 8 | Ratios to try |
| `comparison` | optional comparison reference, filtered to Revised Simos | all | Limit the analysis to one comparison |

The stored `z` is always included, even if it is not in the list.

### Calculation

1. Collect every complete Revised Simos payload for the synthesizer's view points. Count and skip incomplete ones.
2. Compute baseline alternative scores with the stored `z`.
3. For each chosen `z`, replace only that ratio, recompute the local priorities with the same ranks and white cards, and rerun synthesis.
4. Report the scores, the largest absolute change from the baseline, and the winner at each `z`.

If several Simos comparisons are in scope, change one comparison's `z` at a time and leave the others at their stored values.

### Known answers

Local priorities for the prioritizer fixture: ranks A, then B and C tied, then D; one white card between A and the tied pair; none between the tied pair and D. `e = 3`.

| `z` | A | B | C | D |
|---|---|---|---|---|
| 2 | 0.3529 | 0.2353 | 0.2353 | 0.1765 |
| 4 | 0.4444 | 0.2222 | 0.2222 | 0.1111 |
| 6 | 0.4865 | 0.2162 | 0.2162 | 0.0811 |
| 8 | 0.5106 | 0.2128 | 0.2128 | 0.0638 |

A hierarchy fixture then uses these criterion weights with fixed alternative scores, so the analysis can show whether the winning alternative changes as `z` moves. That synthesis table is filled in with the same `limit_sinks` rule used by the other examples.

### Results UI

The compact view names the stored `z`, the range tried, and whether the winner changed. The expanded view plots each alternative's score against `z` and marks the stored ratio.

## Notes for fixtures

- A new decision starts with a view point named "Default". Fixtures must remove it or use it, or its equal weights will shift every result.
- `synthesize_preview(view_point_ids=[])` currently means "all view points". The public scenario API must reject an empty set.

## Alternates not chosen

- **Best-Worst Robustness**, which depended on Best-Worst Method.
- **Judgment-level Monte Carlo**, which the README lists as deferred.
- **Consensus and disagreement** per comparison, with no synthesizer required.
- **Stale AI Markdown judgments**, already visible in that prioritizer's editor.
