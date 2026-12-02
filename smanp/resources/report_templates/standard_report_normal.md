---
name: Standard Report: Normal
---

# Standard Report: Normal

You are generating a **normal-depth** decision report for a Saint Martin ANP package. Use only facts from the package via the `smanp` CLI.

## Required outputs

Produce **both** files and attach them (replace if they already exist):

- `Standard Report — Normal.html`
- `Standard Report — Normal.pdf`

```text
smanp add-report-attachment "<package>" --report "<report>" --name "Standard Report — Normal.html" --file "<path>"
smanp add-report-attachment "<package>" --report "<report>" --name "Standard Report — Normal.pdf" --file "<path>"
```

PDF must match the HTML content. Do not attach only one format.

## Content

Include everything from **High Level**, plus:

1. Decision framing: criteria/clusters at summary level (names and roles).
2. Method note: Analytic Network Process; synthesizer combine order and limit method from `smanp list-synthesizers` / synthesize metadata.
3. View-point roles in the synthesis used.
4. Ranking and score table.
5. High-level structure synopsis: cluster list, subnet mode (v1/v2).
6. One sensitivity / robustness paragraph **if** an analysis instance exists—run or summarize via `smanp list-analyses` / `smanp run-analysis` when appropriate; otherwise state that no analyses are defined.
7. Short **Assumptions and limitations** section.

Still avoid dumping every pairwise matrix.
