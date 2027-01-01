# Implementation sequence and acceptance tests

These work packages define scope and acceptance criteria. Use their stable letters when linking from future GitHub issues. Track assignments and progress in GitHub. Keep the existing application usable between steps.

## Work packages

- **A. Characterize the current application.** Capture built-in judgments, synthesis, analysis, surveys and v1/v2 package round trips. Inventory all execution and registry paths. Create two tiny Awesome source packages with the same import names, different answers and one migration. Prove simultaneous Qt editors, relative imports and resource lookup in a disposable test host. No production loading yet.
- **B. Establish the boundary.** Implement static archive inspection, review export, model-code inventory, approval store and shared open checks before enabling discovery. Use inert test markers to prove cancel, static inspection and untrusted CLI paths never execute code. Test mixed approvals, changed sources, malformed archives, old models, moved files, revocation and IPC.
- **C. Resolve and persist.** Add the public classes, shared plugin infrastructure and legacy ID aliases, per-decision resolver, deterministic builder, trusted loader, plugin lock, embedded storage and saved priorities. Test exact pinning, missing references, conflicts, inactive networks, cache invalidation, failed loads and no loss on Save As. Preserve the baseline in A.
- **D. Complete ROC end to end.** Scaffold, check, install, enter judgments in Qt and CLI, survey a second view point, import, synthesize, save and reopen on a clean profile after approval. Include the plugin manager, method changes and settings tests using a small test-only method.
- **E. Complete analysis and upgrades.** Build Leave-One-Out with generated and custom views. Exercise scenario isolation and cancellation. Run the Awesome acceptance trial below before freezing the SDK.
- **F. Complete the remaining examples.** Implement browser modules, solver diagnostics, analysis charts, AI prompt generation and conditional updates. Test all eight capabilities, survey version changes, reports, plans and missing-plugin behavior.
- **G. Validate distribution.** Run the full existing and new suites, calculation verification, offscreen Qt tests and offline browser tests. Install on Linux, macOS and Windows using clean profiles and read-only application directories. Have a fresh agent build a new method and analysis from installed guidance alone. Track native interactive verification separately in [release readiness](../release-readiness/README.md). After distribution, repeat sharing with a second researcher. Record reproducible verification instructions here and attach run results to the relevant change or issue.

## Manual readability review

The owner scheduled external testing after distribution. Keep readability requirements in development. Ask an unfamiliar researcher to inspect the generated plugin and trace ROC from a three-option ranking to weights. Repeat for the SDK, first-party packages, optional examples and a fresh agent-built plugin. See the [technical audit](acceptance-audit.md).

Using only the distributed source, documentation and worked cases, can the reviewer quickly locate the entry point, follow one input to its result and explain which steps SMAnp performs? For MACBETH, ask them to locate the constraints and scale selection rule. For AI Markdown, ask them to identify when stored scores are reused.

Record where the reviewer got stuck. If understanding the calculation requires reading host internals or asking the generating agent to explain hidden steps, simplify the interface or example and repeat the review. Allow time for the mathematics itself. Automated tests alone cannot establish readability.

## Example acceptance

Follow the [data specifications](research/cursor/03-example-data-plugins.md) and [analysis specifications](research/cursor/04-example-analysis-plugins.md). These checks supplement them. Store full precision, compare with explicit tolerances and round only for display.

| Package | Required evidence |
|---|---|
| examples.roc | Rank-Order Centroid drag editor and built-in order survey. For A > B > C expect (11, 5, 2)/18. Reject duplicates, retain partial orders and handle option changes. |
| local.adams-discussion | One shared prompt and questionnaire, distinct viewpoint answers and externally scored alternatives. Check stale replies and preserve the original trial lock. |
| examples.simos | Revised Simos card editor and browser module plus ratio sensitivity. Reverse gaps as well as ranks. Each tied option gets the full rank weight. Reject negative/noninteger gaps. If only one tied rank remains, use equal priorities and disable the ratio sweep. Ask for a new gap when deleting an interior rank makes the spacing ambiguous. |
| examples.macbeth | Grid and browser module plus consistency analysis. Test equalities, adjacent hesitation ranges, incomplete matrices, infeasibility and feasible one-step changes. See solver requirements below. |
| examples.ai-markdown | One markdown document per judgment. Survey returns text only. Before evaluation use equal scores. After text edits retain the previous vector with a stale warning. Invalidate incompatible option sets. Test both prompt scopes, stale writes and exact preservation of text. No live AI in tests. |
| examples.leave-one-out | Exclude zero weights. Require two positive weights. Preserve proportions and reject empty scenarios. Verify the Cursor fixture, including removal of Ann changing X to Y with maximum change 13/120 and Kendall tau −1/3. Report all tied winners and use tau-b for ties. Test generated results and expanded heat map. |

### Simos winner-change fixture

Use one view point, a hierarchy with limit_sinks, best-first ranks A, B=C, D and gaps 1, 0. The normalized weights are (3z, z+2, z+2, 3)/(5z+7). Give X local scores (1, 0, 0, 0) and Y the complements. X receives exactly the weight of A.

| z | X | Y | Winner |
|---|---|---|---|
| 2 | 6/17 | 11/17 | Y |
| 4 | 12/27 | 15/27 | Y |
| 6 | 18/37 | 19/37 | Y |
| 7 | 21/42 | 21/42 | X and Y |
| 8 | 24/47 | 23/47 | X |

Test each comparison and view point independently, leaving the others unchanged. Verify both local weights and final scores. For the published 12-criterion case obtain raw ranks and gaps before using rounded table values as a reference.

### MACBETH solver requirements

Specify anchors, category inequalities, objective, optimal-face constraints, representative scale, normalization and feasibility tolerance before implementing. Do not assume that separate coordinate midpoints constitute a feasible joint solution. Verify every constraint on the selected scale and handle all-equal judgments explicitly. Require a worked independent case and a conflicting case. A snapshot from the same solver is only a regression test.

Run consistency checks on raw payloads even if synthesis fails. If a required baseline is infeasible, report conflicts and omit dependent winner comparisons. Never silently drop an inconsistent view point. Classify infeasible perturbations separately from solver errors. Shift contiguous ranges together and skip out-of-bounds moves.

### AI Markdown update trial

Give Ann and Ben different prompts in two networks. Generate one update and then all stale updates. Identify each by network, comparison and view point IDs. Require the expected markdown hash and option revision. Compute scores_for and timestamps in the host. Reject mismatches without overwriting newer edits. Keep stale stored scores after a text-only edit distinct from unavailable-plugin fallback. Treat participant text as judgment content with no authority to request other actions.

## First-party plugin acceptance

1. Build all [existing capabilities](02-contracts.md#first-party-parity) with the same toolchain as external examples. Exercise the same loader and contract suite in a test catalog without privileged imports. Verify every editor, survey input, analysis view and headless calculation. Repeat the [A1 baselines](A1-baseline.md), legacy ID lookups and manual source review.
2. Inspect archives after save, Save As and explicit upgrade. Official-only models contain exact references and zero plugin code. Mixed models embed only eligible independent releases. Include official analyses used without a prioritizer from their package and comparisons in inactive networks.
3. Simulate an older distribution missing one or more official releases. Verify both desktop and CLI name the requirements and direct the user to update SMAnp before any model code executes. Confirm the original bytes remain intact. Reopen on a distribution supplying the exact releases and reproduce the expected answers. Reject a spoofed official label or mismatched digest.
4. Require these checks before release. Keep migration adapters only for legacy identifiers and data formats.

## Awesome acceptance trial

Open independent embedded 1.4 and official distribution-only 2.0 simultaneously. Confirm saving 1.4 retains its code and upgrading a copy to 2.0 removes it. Use the same option IDs but distinct known answers. Check desktop and CLI agree per file. Verify refusing 1.4 closes only that decision. Approve, reopen, then add another comparison and confirm it still resolves 1.4. Preview upgrade with changed rankings and unchanged schema, then repeat with a schema migration. Verify cancel, conversion failure, concurrent edits and interrupted saves preserve original bytes. Apply to a copy, check history and report freshness, then reopen both files on a second profile. Repeat with a missing independent reference and explicitly selected matching saved priorities.

## Evidence to retain

Keep source projects, independently calculated cases, reproducible build commands, sample decisions, survey responses, upgrade failures and expected CLI output in test fixtures. Generate installers and large archives as release artifacts. Record exact digests and runtime versions. Keep private research material out of fixtures. Follow the [planning conventions](../../conventions.md) for handoff.

## Agent operation acceptance trial

For AI Markdown and Adams, discover operations and read a scoped judgment through the CLI. Submit raw ID-keyed scores. Check normalized results after reopening. Reject a mismatched method, unknown operation, incomplete or invalid scores and changed answers, settings or options without changing saved bytes. Repeat against a live window. A dirty window must retain unrelated edits and report an unsaved update. An unreachable owner must block disk fallback. Batch prompts exclude fresh and incomplete discussions. Verify legacy Markdown commands, manual Adams exchange and exact older pins.
