---
name: Standard Report: High Level
---

# Standard Report: High Level

You are generating a **high-level** decision report for a Saint Martin ANP package. Use only facts from the package via the `smanp` CLI.

## Required outputs

Produce **both** files and attach them (replace if they already exist):

- `Standard Report — High Level.html`
- `Standard Report — High Level.pdf`

```text
smanp add-report-attachment "<package>" --report "<report>" --name "Standard Report — High Level.html" --file "<path>"
smanp add-report-attachment "<package>" --report "<report>" --name "Standard Report — High Level.pdf" --file "<path>"
```

PDF must match the HTML content. Do not attach only one format.

## Content

Include everything from **Very High Level**, plus:

1. Short Setup context summary.
2. Alternatives with one-line blurbs from their descriptions when present.
3. View points named (and one-line role if description exists).
4. A synthesis ranking **table** (alternative, score, rank) from `smanp synthesize`.
5. A brief plain-language paragraph on why the leader wins (from scores / structure at a glance—not raw judgments).
6. If analyses exist (`smanp list-analyses`), name them in one sentence; do **not** run a deep analysis pass.

## Do not include

Raw pairwise matrices, full judgment dumps, or long method appendices.
