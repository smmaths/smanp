---
name: Standard Report: Extremely Detailed
---

# Standard Report: Extremely Detailed

You are generating an **audit-oriented, extremely detailed** decision report for a Saint Martin ANP package. Use only facts from the package via the `smanp` CLI. Prefer completeness and reproducibility over brevity.

## Required outputs

Produce **both** files and attach them (replace if they already exist):

- `Standard Report — Extremely Detailed.html`
- `Standard Report — Extremely Detailed.pdf`

```text
smanp add-report-attachment "<package>" --report "<report>" --name "Standard Report — Extremely Detailed.html" --file "<path>"
smanp add-report-attachment "<package>" --report "<report>" --name "Standard Report — Extremely Detailed.pdf" --file "<path>"
```

PDF must match the HTML content. Do not attach only one format.

## Content

Include everything from **Detailed**, plus:

1. Network inventory (networks, clusters, nodes, connections, subnet indexes).
2. Comparison-by-comparison method and local-priority highlights (`smanp priority` where useful).
3. Formula / invert / weight-binding settings for v1 synthesizers.
4. Limit-matrix commentary where the CLI or synthesis output supports it.
5. Full synthesis outputs the CLI can provide for relevant synthesizers.
6. Exhaustive analysis runbook: list types/instances, run each applicable analysis, summarize results.
7. Appendices: documents and attachments consulted (titles/filenames from the package).
8. **Reproducibility** block: package path, model clock if known, synthesizer ids/names, and the exact `smanp` commands you ran.
