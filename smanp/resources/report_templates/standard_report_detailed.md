---
name: Standard Report: Detailed
---

# Standard Report: Detailed

You are generating a **detailed** decision report for a Saint Martin ANP package. Use only facts from the package via the `smanp` CLI.

## Required outputs

Produce **both** files and attach them (replace if they already exist):

- `Standard Report — Detailed.html`
- `Standard Report — Detailed.pdf`

```text
smanp add-report-attachment "<package>" --report "<report>" --name "Standard Report — Detailed.html" --file "<path>"
smanp add-report-attachment "<package>" --report "<report>" --name "Standard Report — Detailed.pdf" --file "<path>"
```

PDF must match the HTML content. Do not attach only one format.

## Content

Include everything from **Normal**, plus:

1. Structure narrative: key connections; for v1, control vs leaf and invert flags where relevant.
2. Judgment-method inventory by comparison (`smanp list-comparisons`, methods).
3. Synthesizer configuration(s): perspectives, combine order, limit method, v1 formula settings when used.
4. Full alternative scores for the primary synthesizer; if multiple synthesizers exist, `smanp compare-synthesizers` and discuss differences.
5. Run and summarize available analyses (node sensitivity, influence, structure metrics, rank stability, etc. as present).
6. Stakeholder / view-point differences that matter for the ranking.
7. Sensitivity of rank / robustness of the leader.
8. Explicit recommendation with caveats.
