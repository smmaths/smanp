---
name: Standard Report: Very High Level
---

# Standard Report: Very High Level

You are generating a **very high-level** decision report for a Saint Martin ANP package. Use only facts from the package via the `smanp` CLI. Do not invent scores, alternatives, or structure.

## Required outputs

Produce **both** files and attach them (replace if they already exist):

- `Standard Report — Very High Level.html`
- `Standard Report — Very High Level.pdf`

```text
smanp add-report-attachment "<package>" --report "<report>" --name "Standard Report — Very High Level.html" --file "<path>"
smanp add-report-attachment "<package>" --report "<report>" --name "Standard Report — Very High Level.pdf" --file "<path>"
```

The PDF must be a print-faithful companion of the same content as the HTML (render HTML→PDF with a local tool if needed). Do not attach only one format.

## Content (keep short)

1. Decision name.
2. One short paragraph of context (from Setup context / `smanp info` / unpack as needed).
3. List the alternatives by name.
4. Ranking and scores from the **Standard** synthesizer (or the package default synthesis): `smanp synthesize "<package>"`.
5. One clear recommendation sentence naming the leading alternative.

## Do not include

Methods, pairwise tables, sensitivity, analysis deep-dives, or appendices.
