# A1 — Built-in behavior before plugin loading

[Issue #6](https://github.com/smmaths/smanp/issues/6) · [Work packages](04-issue-breakdown.md#a-baselines-and-feasibility) · [Approval design](01-resolution.md)

**Resume point.** Tests and execution inventory complete against application revision b60cf77. No production changes. Re-run the commands below after registry or loader changes. The follow-up for B1 is static inspection before migration. C5 must resolve the package version conflict below.

## Reproduce

Run from the repository root with the project's dev dependencies. Use a fresh configuration and permit loopback sockets for IPC tests.

```bash
export QT_QPA_PLATFORM=offscreen
export SMANP_IPC_DIR=$(mktemp -d)
export XDG_CONFIG_HOME=$(mktemp -d)
export MPLCONFIGDIR=$(mktemp -d)
python -m pytest -q tests/test_plugin_baseline.py tests/test_migrate.py tests/test_analysis.py
python -m pytest -q -rs --tb=short
```

On this Linux checkout Python 3.14.6 lacked Hypothesis in the default environment. The run used the existing test dependencies via `PYTHONPATH=/tmp/smanp_qa` (Hypothesis 6.179.0). That directory is machine-specific.

| Run | Evidence |
|---|---|
| Before additions, socket-restricted | 300 passed, 1 skipped. Socket creation failed in test_server_list_reports and test_import_dialog. |
| Before additions, loopback enabled | Both affected modules passed (5 tests in test_ipc.py and test_survey_ui.py). |
| Final full run with loopback | 311 passed, 1 skipped. CV-008 explicitly skips the slow full Hamburger.sdmod synthesis. The separate published table test ran. |

## Known answers

[Survey through synthesis](../../../tests/test_plugin_baseline.py) reads the JSON embedded in exported HTML, constructs a participant response, imports it and synthesizes only that participant. The goal connects directly to Electric, Hybrid and Diesel in that order. Divide each row's weights by their sum. The test uses the exported schema, without driving a browser.

| Method | Survey input | Answer | Expected weights |
|---|---|---|---|
| Pairwise | pairwise | E/H, E/D, H/D ratios 3, 3, 1 | 3, 1, 1 |
| Simplified | pairwise | Same pairs, codes +1, +1, 0 | 3, 1, 1 |
| Direct | numbers | 2, 3, 5 | 2, 3, 5 |
| Ratings | categories | poor, fair, good on scale 0.1, 0.4, 0.8 | 1, 4, 8 |
| Ranking | order | D, E, H best first | 2, 1, 3 |
| Ranking with ties | levels | 1, 2, 1 | 2, 1, 2 |

[Analysis checks](../../../tests/test_analysis.py) use Price → Electric, Hybrid at 5:1. Synthesis and structure baseline give 5/6 and 1/6. Two nonzeros in a 3×3 matrix give 200/9 percent connectivity and nilpotency index 2. Under 5% noise Electric wins all 20 trials (seed 1). The same module exercises influence, sensitivity, rank stability, cohorts, CLI and external registration. [Survey tests](../../../tests/test_survey.py) also cover outstanding responses, subnetwork scopes, invalid data and CLI round trips.

## Storage and intentional differences

[Migration tests](../../../tests/test_migrate.py) construct legacy ZIPs from a small model with explicitly substituted v1 keys. They exercise the actual reader and writer. These are synthetic fixtures. Package versions are independent of the v1/v2 subnetwork mode.

- Schema 1 cluster comparisons use source node IDs. Migration consolidates them by source cluster. Price gives Alternatives, Benefits and Risks weights 8:2:1. Upkeep covers only the first two. Agreement at 4:1 preserves the full pairwise payload.
- At 1:1 the partial judgment conflicts. The pairwise geometric mean gives 2 for Alternatives/Benefits before solving the full reciprocal matrix. Its row geometric means are the cube root of 16, 1 and the reciprocal cube root of 16. Normalize these for the merged direct vector. A migration note appears once.
- Saving a copy leaves the original bytes untouched. Ordinary writes use schema 2. Reopening preserves the migrated method, data, document bodies and priorities without repeating the note. Compare semantics across versions, since ZIP bytes and keys can change.
- **C5 compatibility finding.** [Storage](../../../smanp/storage/package.py) already reads schema 3 and writes it for root output models. [Conversion tests](../../../tests/test_conversion.py) cover this path. Reusing 3 for plugins would let existing readers discard unknown content on save. Choose a distinct unsupported version for plugin-bearing models, including converted ones, and test rejection by old readers. The exact number remains open.

## Execution inventory

These are current paths. No plugin approval gate exists in this baseline.

| Entry | Calls and consequences |
|---|---|
| Package open | [CLI](../../../smanp/cli/main.py) _api and [desktop](../../../smanp/ui/main_window.py) _open_path call [DecisionAPI.open](../../../smanp/library.py) → load_package → [Decision.from_dict](../../../smanp/model/decision.py) → [migrate_node_cluster_weights](../../../smanp/model/migrate.py). Direct callers can also enter at storage or deserialization. Inventory raw content before these callbacks. |
| Inactive networks | Migration scans every stored network, resolves legacy methods and calls local_priority. Unreadable legacy entries can be dropped with a note. [merge_partial_vectors](../../../smanp/judgment_import.py) constructs PairwiseMethod directly. Decision.subnetwork_tree follows only active links. The migration test covers a v1 child hidden in v2 mode. Scanning survey scope alone misses it. |
| Registration | The [method](../../../smanp/methods/registry.py) and [analysis](../../../smanp/analysis/registry.py) registries populate process-global dictionaries at import. A repeated ID overwrites its entry. CLI methods and list-analysis-types enumerate them. |
| Judgment editing | [Data panel](../../../smanp/ui/data_panel.py) lists and gets methods directly and branches by ID for editor selection. CLI and UI use DecisionAPI.set_comparison_method, set_judgment and local_priority for lookup, validation and scoring. Supermatrix backfill also resolves methods. |
| Surveys | [Question generation](../../../smanp/survey/spec.py) selects active networks and calls method.elicitation. [Response validation](../../../smanp/survey/responses.py) resolves methods and calls validate and local_priority even before a dry run returns. Import stages maps directly. Guarding set_judgment alone misses this path. |
| Synthesis | DecisionAPI.synthesize and synthesize_preview → _synthesize_with → v1 formulas, converted outputs or prepared matrices. _local_priority_fn delegates to local_priority unless a v2 child supplies the vector. Reused prepared sessions can skip recomputation. The [v1 formula parser](../../../smanp/synthesis/formula.py) parses arithmetic separately. |
| Python execution | [Engine](../../../smanp/synthesis/engine.py) → [stepwise_limit and apply_network_interpreter](../../../smanp/synthesis/stepwise.py). NodeSpec.ensure_compiled handles node interpreters and custom combiners. compile_code executes helper and function source during compilation and evaluates expressions when called. [Converted outputs](../../../smanp/conversion.py) also invoke compile_combiner from _combine. Include network and node interpreters, combiner expressions and decision helper_code in inspection. |
| Analyses | DecisionAPI.add_analysis, update_analysis and run_analysis resolve types and validate options. run_analysis invokes run. [Analysis panel](../../../smanp/ui/analysis_panel.py) separately resolves types and creates options and results widgets. [Analysis context](../../../smanp/analysis/context.py) builds its scaled matrix from root priorities, so avoid assuming equivalence to recursive synthesis. |
| IPC | CLI _live_or_file routes list-reports, add-report, report-instructions, set-report-instructions and add-report-attachment to the [window bridge](../../../smanp/ui/ipc_bridge.py) when registered. An unreachable owner stops the operation. Otherwise commands use disk. Ordinary judgment and analysis commands open files independently. Cover both the already-open window and fresh reads. |
