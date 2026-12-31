# 3. Example data plugins

Decided 2026-12-31. The prioritizer examples are Rank-Order Centroid, Revised Simos, MACBETH, and AI Markdown Prioritizer. Each has a calculation and its own custom editor. Value Function and Best-Worst Method are no longer in this set.

| | Rank-Order Centroid | Revised Simos | MACBETH | AI Markdown Prioritizer |
|---|---|---|---|---|
| Plugin ID | `examples.roc` | `examples.simos` | `examples.macbeth` | `examples.ai-markdown` |
| Input | A strict order of the options | Ranks, ties, white cards, and the ratio `z` | Qualitative differences between pairs | One markdown document per view point |
| Shared settings | No | No | No | No |
| Editor | Drag the options into order | Cards, ties, white-card gaps, and `z` | A comparison grid with the six MACBETH words | Markdown, preview, and a prompt for an AI agent |
| Survey | Built-in `order` | Plugin survey module | Plugin survey module | Plugin survey module: markdown only |
| Teaches | A new formula on a familiar ranking, built-in survey input | Ties, gaps, a numeric ratio, repair | Pairwise qualitative judgments, an LP, inconsistency | Cached agent scores, stale judgments, survey markdown |

SMAnp already has ranking, which turns an order into priorities with rank sums. Rank-Order Centroid uses the same kind of order and a different formula. The other three collect judgments SMAnp cannot collect today.

## Example 1: Rank-Order Centroid

Barron and Barrett (1996). The view point ranks the options from most important to least important. The ROC weight of rank `i` among `n` options is

```text
w_i = (1/n) * (1/i + 1/(i+1) + … + 1/n)
```

These weights are the centroid of all weight vectors that respect the ranking, sum to 1, and stay non-negative. They sum to 1 already. SMAnp still normalizes them.

### Data

The payload is the same shape as built-in ranking: option IDs, best first.

```json
["nd_a", "nd_b", "nd_c"]
```

The first release requires a strict order. Ties are left out, because classic ROC assumes a strict ranking. The built-in ranking-with-ties method remains available when ties are needed.

### Known answers

| Order | Priorities |
|---|---|
| A, B, C | 0.6111, 0.2778, 0.1111 |
| A, B, C, D | 0.5208, 0.2708, 0.1458, 0.0625 |
| Two options, A then B | 0.7500, 0.2500 |

### Editor

A custom drag-to-order list, best at the top. It looks like the built-in ranking editor and still ships with the plugin, because every prioritizer supplies its own editor. The list commits the ordered IDs. SMAnp draws the priorities.

### Survey

Declare `inputs.Order()`. The HTML survey uses the existing order question. No survey module is needed.

### Rules

- Every option appears once.
- A partial order is incomplete. Scores stay equal until the order is complete.
- If an option is added, the payload becomes incomplete. If an option is removed, drop it from the order and keep the rest.

## Example 2: Revised Simos

Figueira and Roy (2002), the SRF cards method. The view point ranks the options, may tie some of them, and places white cards between ranks to show the size of the gaps. The view point also states `z`, how many times more important the most important rank is than the least important rank.

Published ranking runs from least important to most important. The editor shows most important at the top, matching the rest of SMAnp, and the calculation maps that display onto the published ranks.

### Data

One payload per view point:

```json
{
  "ranks": [["nd_a"], ["nd_b", "nd_c"], ["nd_d"]],
  "white_cards": [1, 0],
  "z": 4
}
```

`ranks` is best first. `white_cards[i]` is the number of white cards between `ranks[i]` and `ranks[i+1]`. `z` must be greater than 1.

### Calculation

Follow Figueira and Roy:

1. Reverse the ranks so rank 1 is the least important.
2. `e_r = white cards between rank r and rank r+1, plus 1`.
3. `e` is the sum of those `e_r`. `u = (z - 1) / e`.
4. Non-normalized weight of rank `r` is `1 + u * (sum of e_s for s < r)`. The least important rank gets 1. The most important rank gets `z`.
5. Tied options share their rank's weight.
6. Normalize so the option weights sum to 1.

SMAnp stores full precision. The paper's rounding to two decimals is for published tables, not for synthesis.

### Known answers

Small case: ranks A, then B and C tied, then D. One white card between A and the tied pair. No white card between the tied pair and D. `z = 4`.

Least to most: D, then B and C, then A. White cards 0 then 1. `e = 1 + 2 = 3`, `u = 1`. Non-normalized weights: D = 1, B = C = 2, A = 4. Sum = 9.

| Option | Priority |
|---|---|
| A | 0.4444 |
| B | 0.2222 |
| C | 0.2222 |
| D | 0.1111 |

The paper's 12-criterion example, with `z = 6.5`, is the second fixture. Non-normalized weights are 1.00, 1.92, 3.75, 4.67, 5.58, and 6.50, and the total of those weights over the 12 criteria is 42.25. After normalizing to sum 1, each criterion's share is its non-normalized weight divided by 42.25.

### Editor

A card list. The view point drags cards into order, groups tied cards, sets the white-card count between groups, and enters `z`. The editor shows the resulting priorities after SMAnp computes them. `z` belongs to the view point, not to shared settings.

### Survey

No built-in type fits this payload. The survey module asks the participant to order the options, mark ties, set the gaps, and enter `z`. It returns the same payload as the desktop editor.

### Rules

- Every option appears in exactly one rank.
- `z > 1`. White-card counts are integers ≥ 0.
- Missing `z`, or an incomplete ranking, is incomplete. Scores stay equal until the payload is complete.
- If an option is added, the payload becomes incomplete. If an option is removed, drop it from its rank and drop empty ranks and their neighboring white-card counts.

## Example 3: MACBETH

Bana e Costa and Vansnick. The view point compares options with words, not ratios. For a pair where one option is more attractive, the difference is very weak, weak, moderate, strong, very strong, or extreme. Hesitation may name a run of neighboring categories. Equal attractiveness is also allowed.

### Data

```json
{
  "pairs": {
    "nd_a|nd_b": {"better": "nd_a", "categories": ["weak"]},
    "nd_b|nd_c": {"better": "nd_b", "categories": ["weak"]},
    "nd_a|nd_c": {"better": "nd_a", "categories": ["strong"]}
  }
}
```

`categories` is one category, or several successive categories. Equal pairs use `"equal": true` and no categories.

### Calculation

Solve the published MACBETH linear programs with `scipy.optimize.linprog`, which SMAnp already bundles. The basic scale keeps the order, the equal pairs, and the category constraints. When that scale is not unique, follow-up programs find the minimum and maximum score of each option, and the example uses the average. SMAnp then normalizes the non-negative scores to sum to 1.

If the judgments are inconsistent, the linear program is infeasible. `prioritize()` fails with a message that the qualitative judgments conflict. The editor shows that message and does not invent scores.

A complete answer judges every pair. An incomplete matrix is stored and counts as unanswered, with equal scores, until every pair has a judgment.

### Known answers

The fixture is the three-option case above. Expected scores are computed with the implemented programs and checked against the MACBETH constraints: A above B above C, the A–B and B–C differences inside the weak category, and the A–C difference inside the strong category. A second fixture makes A–B extreme and A–C weak, which must be reported as inconsistent.

Do not hard-code scores from M-MACBETH until the same uniqueness rule is implemented. The test records the scores the example itself produces and checks the constraints.

### Editor

A comparison grid, one cell per pair. The cell offers Equal and the six categories, and allows a neighboring range. The editor commits after each cell. SMAnp draws the priorities or the inconsistency message.

### Survey

The survey module asks the same pairs with the same words and returns the same payload. It does not solve the linear program.

### Rules

- At least two options.
- `better` must be one of the two options in the pair.
- Categories must be successive.
- Adding an option makes the payload incomplete. Removing an option drops pairs that mention it.

## Example 4: AI Markdown Prioritizer

Decided workflow, 2026-12-31. The only input is a markdown document. That document is the prompt used to generate the local priorities. Each view point has its own markdown. There are no settings shared across view points. SMAnp does not call a model. The user gives a prompt to their AI agent, and the agent stores the scores.

### Workflow

1. A new comparison starts with equal scores for every option.
2. The selected view point enters its own markdown. Switching view points loads that view point's markdown and scores. The scores stay equal until that view point's markdown has been evaluated. The editor says the markdown still needs to be evaluated by an AI agent.
3. **Give a prompt to update the priorities** copies a prompt the user can paste into that agent. The prompt offers two choices:
   - **Update only this one**: the current comparison and the current view point.
   - **Update all out of date**: every AI Markdown Prioritizer judgment in the decision whose markdown has no stored scores, or whose markdown changed after the scores were stored.
4. The agent reads the markdown, writes the scores into the decision, and those scores become the cached priorities.
5. Later synthesis uses the cached scores. It does not call a model.

If the markdown is edited after scores were stored, the old scores stay in place and the editor marks them out of date. Synthesis keeps using those cached scores until the user updates them. Equal scores are used only before the first successful update.

### Payload

One payload per view point and comparison:

```json
{
  "markdown": "Price matters most. The cheaper car is clearly better, and Model B is the cheaper one.",
  "scores": {"nd_a": 0.3, "nd_b": 0.7},
  "scores_for": "sha256:…",
  "generated_at": "2026-12-31T14:20:00Z"
}
```

`scores` and `scores_for` are absent until the agent stores them. `scores_for` is a hash of the markdown that was evaluated. If the current markdown hashes to something else, the judgment is out of date.

`prioritize()` returns the stored scores when they exist, and equal scores otherwise. It never calls a model. SMAnp still normalizes the scores.

### Editor

The custom editor is a markdown field with a preview, the status line, and **Give a prompt to update the priorities**. Choosing that button asks which of the two updates to copy. The editor does not ask the user to type the scores. The agent writes them through the CLI.

### Prompt

The prompt follows the report prompts: it names the decision file, the CLI, and the exact judgments to update.

```text
Update the AI Markdown Prioritizer scores in "car-choice.smanp".

Update only this judgment:
- comparison: nc:goal->alternatives
- view point: Ann

Read the markdown:
smanp get-judgment "car-choice.smanp" 'nc:goal->alternatives' --view-point vp_ann

Evaluate that markdown and produce one score per option. Then store the scores
with the hash of the markdown you read:
smanp set-judgment "car-choice.smanp" 'nc:goal->alternatives' --view-point vp_ann --file scores.json

Do not change the markdown. Do not update any other judgment.
```

**Update all out of date** uses the same form and lists every stale judgment. A CLI command such as `smanp prioritizer-prompt` produces either prompt, so the desktop button and an agent use the same text.

### Survey

The survey asks each participant for their own markdown only. The HTML file has no network and does not call a model. After import, each new view point has that participant's markdown and equal scores, so those judgments are out of date. **Update all out of date** is how the sender evaluates a batch of survey answers.

### Tests

A fixture stores a fixed markdown document and a fixed score vector. The live model is not part of the automated test. Tests cover equal scores before an update, cached scores after an update, the out-of-date mark after the markdown changes, and both prompt choices.

## Alternates no longer in the first example set

- **Value Function** and **Best-Worst Method**, the earlier plugin examples.
- **Swing weighting** and **best-worst scaling / MaxDiff**, from the industry-method list.
- **Point allocation**, close to built-in `direct`.
- **Fuzzy pairwise**, if uncertainty output is added later.
