# Saint Martin ANP plugins — implementation baseline

**Research conclusion.** Proceed with the two extension points. Start by proving that a decision can select, approve and reproduce its exact code across the desktop and CLI. Then build one complete Rank-Order Centroid workflow before expanding the SDK. The hardest risk is a decision silently producing different results after a change in code, inputs or runtime.

**Design status — Under review.** The owner decisions below are settled. The remaining design recommendations await acceptance. Track implementation in [#5](https://github.com/smmaths/smanp/issues/5).

[Planning index](../../README.md) · [Workflow](../../conventions.md) · [Decisions 0001–0004 — Versioning, bundled and optional plugins](decisions.md)

The [optional collection](../../../plugins/optional/) owns the six optional packages and their integration tests. See [decision 0004](decisions.md#0004--keep-optional-source-in-smanp) and the [collection plan](../plugin-collection/README.md).

This is the consolidated specification formerly in plugin-research/codex-final. The [Codex proposal](research/codex/README.md) and [Cursor expansion](research/cursor/README.md) remain available as historical research. Their code observations describe the checkout at review time. Recheck them before implementation, particularly the survey and CLI paths.

1. [Resolution, trust and persistence](01-resolution.md) defines what may open, execute, save and upgrade.
2. [Contracts and workflows](02-contracts.md) connects the Python SDK to Data, Analysis, surveys and agents.
3. [Implementation sequence and acceptance tests](03-delivery.md) gives each work package an exit condition, including numerical fixtures.
4. [Proposed issue breakdown](04-issue-breakdown.md) maps the work packages to assignments, dependencies and acceptance criteria.

## Which decisions carry forward?

The [project decisions](decisions.md) supersede earlier guidance where it conflicts. Otherwise the [owner decisions recorded by Cursor](research/cursor/README.md#decisions-needed) govern scope, ahead of the [initial Codex proposal](research/codex/README.md) and preliminary wording elsewhere. The linked Cursor chapters supply detailed examples and sketches. This directory reconciles conflicts. The planning conventions govern tracking and handoff. Treat implementation choices below as recommendations unless listed here as settled. Record subsequent changes here with rationale and affected tests.

| Settled for this release | Consequence |
|---|---|
| Researchers must be able to review a plugin’s structure and Python code by hand, including AI-generated code. | Make the mathematics easy to locate and trace from input to result. Apply the [readability guidelines](02-contracts.md#researcher-readable-plugins) and [manual review](03-delivery.md#manual-readability-review) to the SDK, scaffolds and examples. |
| Every prioritizer supplies a custom PySide6 editor and works in offline participant surveys | Standard controls are reusable. A desktop-only method fails conformance. |
| One package may contribute both extension types | A method-specific analysis needing its implementation ships alongside it. No external dependencies beyond the supported host libraries or dependencies on another plugin. |
| Analyses are read-only | Run changes on disposable scenarios. Preserve the existing synthesis blend across view points. Custom aggregation is deferred. |
| Pin exact releases, including patches | Promoted plugins retain identity. Upgrading is explicit and previews effects. |
| All existing prioritizers and analyses become first-party plugins | Use the [same public architecture](02-contracts.md#first-party-parity) as third parties, including editors, surveys and analysis views. |
| Official releases ship with SMAnp and are never embedded in models | Store exact references. If an older installation lacks a required official release, [prompt the user to update SMAnp](01-resolution.md#official-releases). |
| Unapproved executable content keeps the decision closed | Also cover existing interpreters, combiners and helper code. Review and approval are distinct. An agent may approve only on explicit user instruction naming the exact content through a separate digest command. |
| Five prioritizers and three analyses | Deliver all eight capabilities in six example packages. See [fixtures](03-delivery.md#example-acceptance). |

Restricted execution of model Python remains separate work tracked in [existing issue 3](https://github.com/smmaths/smanp/issues/3). Signing, a marketplace, custom synthesis algorithms and process isolation are outside this release. Approval does not sandbox Python.

## Review findings that change implementation

- **Resolve before constructing the model.** [Package loading](../../../smanp/storage/package.py) calls Decision.from_dict and [legacy migration](../../../smanp/model/migrate.py) can call methods. A prompt in the main window is too late.
- **Separate availability from trust.** A missing reference has no bytes to approve. An unapproved embedded copy blocks opening even if its runtime is incompatible. Saved priorities never bypass approval.
- **A source folder is not a release.** Cursor's development link following edits on reopen conflicts with exact pinning. Make following changes an explicit development session action. A copied or reopened file resolves the snapshot.
- **An agent can lose edits today.** [CLI window routing](../../../smanp/cli/main.py) covers report operations. AI Markdown requires a reliable way to write while its editor is open. Route those operations or refuse unsafe writes.
- **The examples need independent checks.** MACBETH cannot validate its own correctness by saving its first output. Simos needs a downstream winner-change fixture. Both are addressed in the delivery plan.
- **The installed application must prove the SDK works.** A repository-only test misses bundled interpreter, Qt, browser and filesystem constraints.

## Remaining release decisions

These need evidence during implementation. None prevents the first work package.

| Before | Decision or evidence needed |
|---|---|
| Publishing SDK 1.0 | Choose and document the API 1 compatibility period, supported runtime matrix, archive limits and licensing terms for templates and examples. |
| Accepting custom survey modules | Prove a browser test path in the installed distribution. Document which checks require an external browser and how the author sees incomplete verification. |
| Calling the example MACBETH | Record the exact mathematical formulation, tie-breaking rule, independent reference answers and attribution. Resolve any discrepancy before shipping under that name. |
| Release | Decide how to communicate the limitations of old hosts opening code-only v2 files and whether future formats should require a newer reader. |

For rationale and alternatives see [Cursor's comparison](research/cursor/08-codex-comparison.md). Keep both research directories intact.
