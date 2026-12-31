# Participant questionnaires

Collect local priorities from people who do not have SMAnp installed.

```bash
# 1. (optional) tune wording / leave questions out
smanp list-comparisons model.smanp
smanp set-survey model.smanp <comparison-key> --prompt "With respect to {source}, which matters more?"
smanp set-survey model.smanp <comparison-key> --exclude

# 2. one offline HTML file to email around
smanp export-survey model.smanp --html questionnaire.html

# 3. participants send back response-*.json; each becomes a viewpoint
smanp import-responses model.smanp response-*.json
```

## Desktop workflow

Choose **File → Export Survey…** or **Data → Survey → Export Survey…**. The
preview uses the open model, including unsaved edits. Review the counts and
skipped comparisons, edit the title and introduction, then choose **Save HTML…**.
The suggested file sits beside the model. Opening the saved survey in a browser
lets you check it before sharing.

Choose **Import Survey Responses…** from either menu. Add JSON files or paste
one response at a time. Select a row for counts by network. If a name is taken,
the default is **Skip**. **Keep both** adds a suffix. **Replace** clears that
view point’s judgments in the covered networks and overwrites its description.
If another row in the batch would be superseded, the preview identifies it.

**Import anyway** allows a changed model only if every answer still fits.
Invalid responses leave the model untouched and do not block other responses.
After import, Data opens at the first imported view point and its first answered
network. Save the model to keep the changes.

## Subnetworks

Export visits the root first, then each child in the active tree. The network
picker, path and progress separate questions that use the same names. A v1
control network still asks for host weights. In v2 a connection supplied by a
child is listed as skipped. For inverted factors the survey asks which item
has more of the factor and explains the effect of a higher score. Two nested
inversions cancel. Custom wording takes precedence.

Use `smanp export-survey model.smanp --network <id>` for one network. The
response records that scope, so import needs no network flag. The CLI reports
counts per network. `set-survey` finds the network owning a unique comparison
key. Subnetworks must form a tree. Shared children and cycles are invalid.
To change modes with subnetworks, [convert a copy](subnetwork-conversion.md) and export a fresh survey.

## What participants do

Open the HTML file in any browser (no install, no network, no account). They
enter **their name** and, optionally, a **viewpoint name** (blank means use their
name), answer one question per page, then **Save response file** and send it back.
If attachments are blocked, **Show response text** lets them paste the JSON into
an email.

**Finding their way.** Each question page starts with cascading pickers that
mirror the app: *Compare* (Groups or Elements), *With respect to* (a cluster, or
a node grouped by its cluster), and *Compare elements of* (the destination
cluster, only when the node has several). Each entry is marked ✓ done, ◐ started
or • not started. **All questions** opens an outline grouped by cluster, with
**Next unanswered question**. The bar counts *judgments* (pairs, ratings, ...),
not questions, so a ten-pair question weighs more than a two-option one, and
half-finished questions count.

**Coming back later.** Every change is saved to the browser's `localStorage`
(per questionnaire structure, so a re-sent questionnaire with new wording keeps
the answers). The header shows when it last saved; if the browser blocks storage
(private browsing), it warns and the intro page explains. **Save a copy** (any
time) downloads the same file format as the final response, plus the
half-answered pages, and **Your details** > *Load it here* restores it on any
computer. **Clear my saved answers** is for shared machines.

Only complete answers are exported; unanswered questions are left out and
import as "no judgment" (equal weights).

## Importing

* Each response file becomes a viewpoint named after the participant's viewpoint
  name. Existing name: `--on-conflict error` (default), `rename` (adds ` (2)`),
  or `replace` (clears judgments within the survey scope first).
* Every answer is validated first (unknown options, non-positive ratios,
  unknown rating words, non-finite numbers); a bad file changes nothing.
* A response is tied to the model's **structure fingerprint** (comparison keys,
  methods, option ids). If the model changed after export, import refuses unless
  `--force`. Wording, `ask` flags and names do not affect the fingerprint.
* `--dry-run` reports what would be imported.

## Wording

Each comparison gets a derived prompt, for example *"With respect to “Price”,
how do the alternatives compare?"*, plus method instructions and the source
node's description as context. A model can override per comparison
(`Network.comparison_survey[key]`, saved in the `.smanp`):

| Field | Meaning |
|---|---|
| `prompt` | Question text |
| `instructions` | How-to text under the question |
| `help` | Context box above the question (defaults to the source node description) |
| `pair_question` | Per-pair question for pairwise methods |
| `ask` | `false` leaves the comparison out |
| `pair_mode` | Pairwise only: `full` or `spanning_first` (see below) |
| `reference` | Pairwise only: default reference option (id; the CLI also accepts a name) |

Text may use `{source}`, `{dest}` (alias `{cluster}`) and `{model}`.

## Formats

`smanp export-survey --spec survey.json` writes the renderer-neutral spec
(`format: smanp-survey`): `items[]` with `key`, `method`, `section`, `prompt`,
`instructions`, `help`, `options[]` and an `input` descriptor. A response
(`format: smanp-response`, `version: 1`) is:

```json
{
  "format": "smanp-response", "version": 1,
  "model": {"fingerprint": "..."},
  "participant": {"name": "Ada Lovelace", "viewpoint": "Fleet analyst"},
  "submitted_at": "...",
  "answers": {"<comparison key>": <the method's own payload>}
}
```

Single-network surveys retain the version 1 format and fingerprint. Models
with subnetworks use survey and response version 2, even when exported with a
single network selected. The spec lists `networks` with `id`, `label` and a
root-to-network `path`. Each item and skipped entry carries its `network_id`.
The fingerprint also covers the active links and mode.

The response copies the survey’s `model` object, including `network_ids` and
the selected `network_id` (null for the whole model). The participant still
creates one view point. Each network has its own answers, for example

```json
{
  "answers": {
    "net_root": {"comparison_a": {"option_a": 2, "option_b": 1}},
    "net_costs": {"comparison_b": {"option_c": 4, "option_d": 2}}
  }
}
```

The browser saves drafts by network and comparison. Import validates all
groups before updating any judgments, even with `--force`.

## Pairwise variants

`pairwise` and `simplified` share the `pairwise` primitive; they differ only in
the ordered `steps` they declare, each step carrying the payload value to store
for `a|b`:

| Method | Steps (first dominates, equal, second dominates) | Stored value |
|---|---|---|
| `pairwise` | 17 steps, 9 to 1 to 9 | Saaty ratio (`9`, `1`, `1/9`, ...) |
| `simplified` | 5 steps: Strongly, Moderately, Equal, Moderately, Strongly | Code `2, 1, 0, -1, -2` (positive = first over second); the model's `prefer` / `strongly_prefer` turn codes into ratios |

## Spanning set first (wide pairwise comparisons)

With more than 4 options, a pairwise question starts with only the `n-1`
comparisons of every option against one **reference** option (5 options: 4
pairs instead of 10; 8 options: 7 instead of 28). Participants can change the
reference, then press **Compare more pairs** to add the rest; those extra pairs
cross-check the first set. Control it per comparison:

```bash
smanp set-survey model.smanp <key> --pair-mode full                    # always show every pair
smanp set-survey model.smanp <key> --pair-mode spanning_first --reference "Baseline"
smanp set-survey model.smanp <key> --pair-mode default --reference ""  # back to the >4 rule
```

Why a star and not a chain: in a simulation with noisy judgments a star around
one reference had a lower average error than a chain (no two options are more than
two comparisons apart, so errors do not accumulate along the chain). Pick a
reference that participants know well and that is not an extreme item, so no
comparison needs a ratio beyond 9.

A question counts as answered once its answered pairs **connect every option**,
whichever pairs they are. Incomplete matrices are solved with Harker's method,
which reproduces the exact weights for consistent judgments. With no redundant
pairs there is no consistency check, so recommend the extra pairs where accuracy
matters. The importer rejects pair sets that leave options unconnected (e.g.
`a|b` and `c|d` only), because they say nothing about how the groups compare.

## Adding a judgment method

Implement `JudgmentMethod.elicitation()` and return one of the input
primitives (`pairwise`, `numbers`, `categories`, `order`, `levels`) with the
payload shape the method already uses. Renderers only know the primitives, so a
method that reuses one needs no renderer changes. Methods that return `None`
(or ratings with no rating scale) are listed under `skipped` in the spec.

## Adding a renderer

Read the spec, render each `input.type`, and emit the response format above.
HTML is `smanp/survey/html.py` + `smanp/resources/survey/survey.html`. A
spreadsheet or form renderer would be another module over the same spec.
