# SMAnp optional plugins

The standard installation excludes these six independent Python packages for [Saint Martin ANP](https://github.com/smmaths/smanp). Each folder has its own version, entry points and worked material. The [catalog](catalog.json) records plugin IDs, versions, SDK API levels, capability data versions and archive digests.

| Package | What you can do |
| --- | --- |
| [Adams AI Discussion](adams-discussion/) | Score a shared questionnaire separately for each viewpoint with an external AI harness. |
| [AI Markdown](ai-markdown/) | Turn free-form text into reviewed priorities through an external AI. |
| [Leave-One-Out](leave-one-out/) | Measure the effect of removing each viewpoint from synthesis. |
| [MACBETH](macbeth/) | Derive a scale from qualitative differences and inspect consistency. |
| [Rank-Order Centroid](roc/) | Convert a strict ranking into weights. |
| [Revised Simos](simos/) | Weight ranked groups with white cards and explore sensitivity to the importance ratio. |

## Build one package

Install a recent SMAnp with the prioritizer operation SDK in an isolated Python environment. The [verification workflow](../../.github/workflows/optional-plugins.yml) tests against the wheel built from this checkout. From this repository root, use the following commands. The ROC README retains its original examples/roc path to preserve the published digest. Use plugins/optional/roc here.

```sh
smanp plugin check --static plugins/optional/roc
smanp plugin build plugins/optional/roc
smanp plugin inspect plugins/optional/roc/examples.roc-1.0.0.smanpplugin
```

Compare the inspected digest with catalog.json and review the Python and survey code. If you trust the release, use `smanp plugin install ARCHIVE --digest DIGEST` with the archive path and inspected digest. Restart the desktop and choose the method in Prioritization Data or the analysis in Analysis. A digest checks identity. Approved code runs with your account permissions.

These plugins are optional. A saved decision can embed redistributable independent code. Installing a newer release leaves existing decisions pinned. The [Adams trial](adams-discussion/trial/) preserves the original 0.1.0 decision. For the current CLI-enabled example, run demo.py followed by score_demo.py from its package directory with the same new output folder.

## Verify and contribute

Use an installed SMAnp wheel and install pytest, pytest-qt and Playwright. The offline browser tests require Google Chrome or Chromium on PATH. From the repository root, run `python -m pytest -q -rs plugins/optional/tests` against the checkout. To verify the installed wheel, copy this directory outside the checkout, enter the copy and run `python -I -B -m pytest -q -rs tests` and `python -I -B adams-discussion/verify.py`. Use an isolated account for unreviewed changes. The integration tests exercise real Qt, local IPC, archives and CLI operations.

Start with [AGENTS.md](../../AGENTS.md), the [planning index](../../planning/README.md) and the [SDK guide](../../docs/plugin-sdk.md). Keep package IDs stable. Check each package for its own license terms. This collection does not require independent authors to host their work here.
