# Plugin architecture issue breakdown

**Tracking** — [Parent issue #5](https://github.com/smmaths/smanp/issues/5). A1 through G1 are stable planning IDs. Phases A through C have linked sub-issues. D–G remain proposals.

[Project specification](README.md) · [Delivery plan](03-delivery.md) · [Planning conventions](../../conventions.md)

## Parent — Implement the Saint Martin ANP plugin architecture

A researcher can build a prioritizer or analysis with an agent, check the mathematics by reading the Python, use it in SMAnp and share a reproducible decision with another researcher. The recipient controls whether unfamiliar code runs.

Close the parent after [first-party parity and distribution checks](03-delivery.md#first-party-plugin-acceptance) pass, the eight example capabilities in six packages pass the [example checks](03-delivery.md#example-acceptance), the [Awesome upgrade trial](03-delivery.md#awesome-acceptance-trial) passes, and G1 supplies technical release evidence. External researcher reviews and sharing trials follow distribution. Native desktop verification and release decisions belong to [release readiness](../release-readiness/README.md) in #18.

## How to assign the work

Revisit later groups after the prototype and the first complete prioritizer. Keep each ID stable when adding GitHub links. Track assignment, progress and evidence on GitHub.

Each row defines one assignment. **Needs** lists direct prerequisites for completion. Design and test preparation may start earlier. Independent rows may proceed together. Each future issue should link to its row, the group's specification and applicable tests. Include regression tests with each change. G1 verifies the assembled distribution.

## Researcher readability across issues

Apply the [readability requirements](02-contracts.md#researcher-readable-plugins) to handwritten and agent-generated plugins alike. Keep worked cases for D5, E3, F1–F3 and G1 available for external review after distribution.

Give a researcher unfamiliar with the implementation the distributed source, README and worked inputs. Ask them to find the calculation, trace one input through the method and identify what SMAnp does for it. Record the case, files followed, unclear steps, corrections and repeat review. If they need the agent or host internals to explain an essential step, fix the responsible SDK, scaffold or example before accepting it. Allow for the complexity of the mathematics. See the [manual review procedure](03-delivery.md#manual-readability-review).

## A. Baselines and feasibility

See the [A1 regression baseline and execution inventory](A1-baseline.md) and [A2 version coexistence experiment](A2-prototype.md). Use [work package A](03-delivery.md#work-packages). Keep prototypes isolated from production loading.

| ID | Assignment | Needs | Evidence for acceptance |
|---|---|---|---|
| A1 [#6](https://github.com/smmaths/smanp/issues/6) | Capture existing behavior | — | Reproducible built-in judgment, synthesis, analysis, survey and v1/v2 round-trip cases. Inventory execution and registry paths across library, CLI and desktop. |
| A2 [#7](https://github.com/smmaths/smanp/issues/7) | Prove simultaneous plugin versions | — | Two Awesome packages with identical import names return distinct answers in one process. Exercise relative imports, resources, dataclasses and both Qt editors. Supply one migration fixture and document limitations. |

## B. Approval before execution

Follow the [open protocol](01-resolution.md#open-protocol), [B1 inspection contract](B1-inspection.md) and [B2 approval store](B2-approvals.md). This applies to existing model code as well as new plugins.

| ID | Assignment | Needs | Evidence for acceptance |
|---|---|---|---|
| B1 [#8](https://github.com/smmaths/smanp/issues/8) | Inspect archives and inventory code statically | A1 [#6](https://github.com/smmaths/smanp/issues/6) | Reject malformed or ambiguous archives. Enumerate embedded sources, survey modules, interpreters, combiners and helpers across inactive networks without executing them. |
| B2 [#9](https://github.com/smmaths/smanp/issues/9) | Store and revoke approvals | B1 [#8](https://github.com/smmaths/smanp/issues/8) | CLI and desktop agree on exact digests, decision scope and installed trust. Exercise changes, moved files and revocation. |
| B3 [#10](https://github.com/smmaths/smanp/issues/10) | Enforce approval on every open path | B2 [#9](https://github.com/smmaths/smanp/issues/9) | Inert execution markers stay untouched on refusal, mixed approval and untrusted reloads. Cover legacy migration, library, desktop, CLI and IPC. |
| B4 [#11](https://github.com/smmaths/smanp/issues/11) | Export source for AI-assisted review | B1, B2 | Produce a readable source tree, inventory and prompt with matching digests. Review never approves. A separate explicit trust command requires the requested digest. |

## C. SDK, loading and persistence

Follow [contracts](02-contracts.md), [storage rules](01-resolution.md#storage-and-reproduction) and [decision 0001](decisions.md). B3 must precede production execution of external code.

| ID | Assignment | Needs | Evidence for acceptance |
|---|---|---|---|
| C1 [#12](https://github.com/smmaths/smanp/issues/12) | Define the public Python API | A1, A2 | Minimal prioritizer and analysis demonstrate typed inputs, settings, diagnostics and explicit calculation entry points. Show where validation and normalization occur without importing Qt. |
| C2 [#13](https://github.com/smmaths/smanp/issues/13) | Resolve methods per decision | C1 | Preserve legacy IDs through aliases and A1 results through the shared public API. Temporary adapters must be retired by D4 and E2. Two catalogs remain independent and reject collisions. |
| C3 [#14](https://github.com/smmaths/smanp/issues/14) | Build and load immutable source packages | A2, B3, C1 | Repeated builds yield the same digest. Review exports retain readable source. Approved versions load side by side without pip or global path changes. |
| C4 [#15](https://github.com/smmaths/smanp/issues/15) | Manage installed and development versions | C3 | Install, list, export, disable, remove and explicitly reload linked sources. Snapshots remain stable after local edits. |
| C5 [#16](https://github.com/smmaths/smanp/issues/16) | Embed and resolve locked versions | C2, C4 | Test [official references and update messages](01-resolution.md#official-releases), independent embedding, promotion, inactive references and redistribution exceptions in the new schema. Missing and conflicting versions never trigger substitution. |
| C6 [#17](https://github.com/smmaths/smanp/issues/17) | Preserve unavailable data and saved priorities | C5 | Save As retains opaque data. Only matching, validated saved values work after opt-in. Changes invalidate caches and results show provenance. |

## D. First complete prioritizer

Use the [Data, survey and CLI contracts](02-contracts.md) and [ROC example](research/cursor/03-example-data-plugins.md). D5 is the first end-to-end trial.

| ID | Assignment | Needs | Evidence for acceptance |
|---|---|---|---|
| D1 | Host custom Data editors | C6 | Migrate all six prioritizers and editors to public plugins. Exercise settings shared across view points, private drafts, diagnostics, theme changes, option repair and destructive method changes with a test method. |
| D2 | Add Configuration → Plugins | B4, C5 | Identify official releases managed by SMAnp. Inspect installed and decision-specific versions, usage and trust. Install, disable, remove and export without losing embedded copies. E4 supplies upgrade actions. |
| D3 | Provide CLI discovery and authoring tools | C4, C2 | Scaffold, describe, check, preview and build. Generated README points to calculation, input and worked test. Keep UI separate. Static checks run no project code. |
| D4 | Support offline survey questions | C6 | Verify all six official prioritizers use public survey hooks. Test built-in descriptors and a small custom browser module, draft restoration, progress, offline behavior, fingerprint changes and validated imports. Identify skipped browser checks. |
| D5 | Ship Rank-Order Centroid | D1, D2, D3, D4 | Create through the scaffold, enter via Qt and CLI, survey another view point, synthesize and reopen on a clean profile after approval. A reviewer traces the three-option result (11, 5, 2)/18. |

## E. Analyses and upgrades

Use the [analysis contract](02-contracts.md#analysis) and [upgrade transaction](01-resolution.md#upgrade-transaction). Complete E3 and E4 before freezing the public API.

| ID | Assignment | Needs | Evidence for acceptance |
|---|---|---|---|
| E1 | Implement read-only analysis scenarios | C6 | Match full synthesis for both subnetwork modes and combine orders. Reject empty selections. Scenario changes leave the original untouched. |
| E2 | Host analyses in desktop and CLI | E1, D3 | Migrate all six existing analyses to first-party plugins using only the public SDK. Test applicability, defaults, custom and generated views, cancellation and equivalent headless JSON. |
| E3 | Ship Leave-One-Out | E2 | Verify the Ann winner change, ties and zero weights. Trace removal and renormalization independently of the heat map. |
| E4 | Preview and apply plugin upgrades | D2, D5, E2 | Run the Awesome trial including changed results with unchanged schema, migrations, concurrent edits, rollback, history and report freshness. |

## F. Advanced examples and integration

Use the [prioritizer designs](research/cursor/03-example-data-plugins.md), [analysis designs](research/cursor/04-example-analysis-plugins.md) and [numerical acceptance cases](03-delivery.md#example-acceptance). Each package includes its own worked inputs and manual review.

| ID | Assignment | Needs | Evidence for acceptance |
|---|---|---|---|
| F1 | Ship Revised Simos and ratio sensitivity | D5, E2 | Trace gaps and tied ranks from cards to weights. Match the survey payload and verify the winner changes on either side of z = 7. |
| F2 | Ship MACBETH and consistency analysis | D5, E2 | Document formulation and attribution first. A reviewer locates objectives, constraints and scale selection. Verify independent answers, infeasibility and valid perturbations. |
| F3 | Ship AI Markdown Prioritizer | D5 | Trace equal, cached and stale scores. Test text-only surveys, both prompt scopes and revision-checked writes through the owning window without a live model. |
| F4 | Integrate agent guidance, plans and reports | E3, E4, F3 | Exercise installed authoring guidance, plan validation, report provenance, stale scores, missing plugins and concurrent writes. Require agents to explain the calculation path in generated projects. |

## G. Release verification

| ID | Assignment | Needs | Evidence for acceptance |
|---|---|---|---|
| G1 | Verify installed distributions and SDK guidance | F1, F2, F4 | Require the [first-party acceptance tests](03-delivery.md#first-party-plugin-acceptance) on installed builds. Run regression, calculation, Qt and browser suites. Test clean installs on Linux, macOS and Windows. A fresh agent builds both extension types from installed guidance alone. A second researcher reviews and uses them after distribution. Hand off release decisions to [#18](https://github.com/smmaths/smanp/issues/18) and [retain evidence](03-delivery.md#evidence-to-retain). |

### #5 extension following the Adams trial

Include [prioritizer operations](02-contracts.md#prioritizer-operations-for-external-agents) in the SDK, CLI, desktop and examples. Run the [agent operation checks](03-delivery.md#agent-operation-acceptance-trial) before closure.
