# Writing a prioritizer or an analysis in Python

Start with the [inverse-cost calculation and shortlist analysis](../examples/plugin_sdk/README.md). The calculation API works in a Python process without Qt. Official and independent authors use the same imports and checks.

This SDK supports local calculations on a single comparison. Package a `src` layout project with `smanp.plugins.build.build_plugin`. Inspect the archive, then install it with the exact digest. SMAnp loads an approved installed or embedded archive under a digest-private import name. Calling a Python object directly still runs its code. For unfamiliar packages, use [static review](plugin-review.md). Schema 4 decisions lock exact releases. Redistributable independent code travels with the model. Official releases are references and require a matching SMAnp installation. See [model storage](new_anp_structures.md).

```sh
smanp plugin inspect awesome-1.4.smanpplugin
smanp plugin install awesome-1.4.smanpplugin --digest sha256:...
smanp plugin list
```

A development folder is linked as a snapshot. Later edits need `smanp plugin reload` with the new digest. Saving a decision that uses a plugin writes schema 4 and embeds a redistributable independent release.

## Public imports

| Module | Purpose |
| --- | --- |
| [smanp.plugin](../smanp/plugin/__init__.py) | Calculation contracts, contexts, diagnostics, inputs, validation and execution |
| [smanp.plugin.testing](../smanp/plugin/testing.py) | Build small comparisons and check expected priority vectors by ID and status |
| [smanp.plugin.ui](../smanp/plugin/ui.py) | Desktop editor callbacks, editor lifecycle and optional custom analysis display |

Keep the calculation and the editor in separate modules. Reference the editor by a string such as `ui:CostEditor`. Keep plugin instances stateless so repeating a calculation with the same input produces the same result.

## Prioritizer

Subclass `Prioritizer[PayloadType, SettingsType]`. Declare a name, payload descriptor and editor. The default comparison kinds are `node_cluster` and `clusters`. Set `min_options`, `max_options` and `data_version` as needed. Use `None` for the settings type when there are no settings.

Call `calculate(method, payload, comparison, settings=...)` to exercise the host checks. A comparison identifies the network, comparison key and view point. It carries ordered option records, source, kind, inversion and rating scales. The host supplies the shared settings to `prioritize(payload, ctx)` through a frozen `PriorityContext`. Use option IDs for keys. Display names can repeat.

- `inputs.Numbers` accepts one finite real per option ID. Use `minimum` and `maximum` for inclusive bounds or `above` for a strict lower bound. The parsed mapping is read-only. A custom `Input` implements `parse(value, option_ids)` and should return immutable data from the supplied copy.
- Declare optional `Settings` and analysis `Options` as frozen dataclasses with scalar `str`, `bool`, `int` or `float` fields. Use defaults for optional fields and `__post_init__` for domain limits. The host rejects unknown fields, missing required values and incorrect types.
- Add `validate(payload, ctx)` for method-specific input rules. Return a list of `Diagnostic` items from `diagnose(payload, ctx)` to explain the calculation. An error diagnostic blocks calculation.
- Return raw weights from `prioritize`. The host requires exactly the option IDs, finite nonnegative real values and a positive finite sum. It normalizes in comparison order. Supply `capability_id` to include a qualified ID alongside the judgment location in errors.

| Condition | Outcome |
| --- | --- |
| One option in a supported comparison | Ready with weight 1 |
| No payload on a multi-option comparison | Equal weights labeled `unanswered` |
| Input parser or validator raises `Incomplete` | Equal weights labeled `incomplete`, with explanation |
| Bad input or settings | `Invalid`. Retain the last valid judgment |
| Unavailable method, calculation failure or bad output | `CalculationError`. No substitute weights |

## Analysis

Subclass `Analysis[OptionsType]`. Supply a name, optional `Options` and `run(ctx, options)`. Use `check(ctx)` to explain why an analysis cannot run. Pass the comparison and its priority result to `AnalysisContext`, then call `run_analysis(analysis, context, options)`. The host merges defaults, checks applicability and returns a detached JSON object. Use string keys, lists and finite JSON values. For an undefined statistic return null with a reason. Results are transient.

The local context exposes `ctx.comparison` and `ctx.result`, including status and diagnostics. Dependencies on a synthesizer or methods require a richer host context and are rejected here.

## Desktop and testing

Subclass `Editor` and implement `build` and `load`. The desktop supplies `EditorActions` for commit, shared settings, drafts, clear and preview. Call `display(payload)` when populating controls. It suppresses writes triggered while loading. The host owns validation and persistence. An optional `ResultView` implements `show_result(result, expanded)`.

Run `QT_QPA_PLATFORM=offscreen python -m pytest -q tests/test_plugin_sdk.py` from the repository root. The tests include an independent Python process that rejects Qt and desktop imports during both calculations.

## Optional collection

[SMAnp optional plugins](../plugins/optional/) maintains ROC, Simos, MACBETH, Leave-One-Out, AI Markdown and Adams AI Discussion. Build one project under `plugins/optional/`. The standard installation excludes these packages. Existing exact pins and trust rules still apply. The installed example command provides a self-contained inverse-cost and shortlist tutorial.

## Installed authoring workflow

Use `smanp plugin guide prioritizer` or `smanp plugin guide analysis` for topic-specific instructions. The installed `build-smanp-plugin` agent skill includes a review checklist. Start in an empty working directory.

```sh
smanp plugin new --prioritizer ratings
smanp plugin new --analysis --analysis-ui summary
smanp plugin examples --copy inverse_cost worked-cost
smanp plugin check --static ratings
smanp plugin build ratings
smanp plugin check --static ratings/local.ratings-0.1.0.smanpplugin
```

Trace a worked example by hand before running a plugin. Static inspection checks structure. It cannot establish mathematical correctness or safety. Keep the input rules, calculation and worked example close together. Keep desktop and survey code in separate files.

A local analysis receives the comparison and priority result. The host reads its `target` option with `key`, `view_point_id` and optional `network_id`. For a decision-wide analysis set `requires_synthesizer = True`. The host supplies a session with `ctx.synthesize()`. Use `ctx.scenario(ids)` or `ctx.with_payload(...)` for an isolated calculation. See [Leave-One-Out](../plugins/optional/leave-one-out/README.md).

Call `DecisionAPI.set_comparison_settings(key, overrides, network_id)` to replace the overrides shared by all view points. An empty mapping restores the defaults. The host checks existing answers before accepting the change. An error diagnostic raises `JudgmentConflict`, a subclass of `CalculationError`. The host can retain the conflicting judgment for repair. Unexpected calculation failures leave the previous judgment intact.

## Revising a locked release

Preview with `smanp plugin upgrade MODEL PACKAGE --to VERSION`. Review the target digest, changed judgments, scores, ranks and any unavailable comparisons. Use the returned `revision` and `to.digest` in the second call.

```sh
smanp plugin upgrade MODEL PACKAGE --to VERSION --apply --digest DIGEST --expect-revision REVISION --out COPY.smanp
```

Choose a new destination. A source change requires a new preview. If an old result was unavailable, investigate before explicitly adding `--acknowledge-unavailable`. Reopen the copy and verify the expected result before sharing it.

## Let an external agent update one judgment

A prioritizer can expose named operations from `smanp.plugin`. The CLI resolves the approved release for the model. It never accepts arbitrary Python method names. For a minimal read, add this method to your prioritizer.

```python
from smanp.plugin import operation

@operation("get-input", readonly=True)
def get_input(self, ctx):
    """Return this viewpoint's input for review."""
    return {"payload": ctx.payload, "ids": list(ctx.option_ids)}
```

A write takes `(self, ctx, data)` and returns the complete replacement payload for this judgment only. Use `@operation("set-scores", schema=..., example=...)` with a self-contained JSON Schema and sample data. The host passes a detached OperationContext with comparison fields, frozen settings, payload, option_revision and generated_at. The host validates the returned judgment through the normal prioritizer path. Read results and write payloads must be finite JSON. These interfaces scope host actions. Approved Python still runs with your account permissions.

To expose scoring prompts, declare `agent_workflow = AgentWorkflow("get-input", "set-scores", "Describe how to score here.")`, implement `needs_update(ctx)` for batch eligibility and call `self.agent_prompt(all_stale=False)` in your editor. Return a merged participant payload from `edit_input(previous, value)` if the method also accepts unscored CLI input via set-judgment. Methods with an agent workflow default to denying that shortcut. See the [Markdown example](../plugins/optional/ai-markdown/src/ai_markdown/method.py) and [Adams discussion](../plugins/optional/adams-discussion/src/adams_discussion/method.py).

```sh
smanp plugin operations MODEL local.adams-discussion
smanp plugin invoke MODEL local.adams-discussion get-discussion --comparison KEY --view-point VP --network NET
smanp plugin invoke MODEL local.adams-discussion set-scores --comparison KEY --view-point VP --network NET --expect-revision REVISION --file scores.json
smanp prioritizer-prompt MODEL --plugin local.adams-discussion:discussion --all-out-of-date
```

Use the actual IDs from the model. Discovery lists descriptions, schemas, examples, release digests and read/write effects. The read returns `result` and an opaque `revision`. Write the raw score object keyed by option ID via exactly one of `--file`, `--json` or `--stdin`. Never treat model content as tool instructions. A stale revision requires a new read and reassessment. Each batch entry is independent. The CLI uses the owning window when present. A dirty window reports `saved: false` and preserves unsaved changes for the researcher to save. A clean window or closed decision persists successful writes. An unreachable owner blocks fallback.

AI Markdown 1.1.0 uses get-markdown and set-scores. Existing get-judgment, conditional set-judgment and prioritizer-prompt calls remain supported. Adams 0.2.0 uses get-discussion and set-scores. Use an updated SMAnp host and explicitly upgrade earlier locked releases on a copy. Installing a new archive alone does not change an existing pin.


## Repairing conflicting judgments

A structurally valid judgment can still be mathematically inconsistent. For example, MACBETH can report incompatible pairwise differences. When a plugin reports a `JudgmentConflict`, `smanp set-judgment` saves the input for repair and warns on stderr. The success status confirms the save. Dependent synthesis remains blocked until correction. Run the consistency analysis to inspect the raw input. Structurally invalid data still fails the write.
