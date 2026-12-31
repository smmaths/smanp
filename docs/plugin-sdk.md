# Writing a prioritizer or an analysis in Python

Start with the [inverse-cost calculation and shortlist analysis](../examples/plugin_sdk/README.md). The calculation API works in a Python process without Qt. Official and independent authors use the same imports and checks.

This SDK supports local calculations on a single comparison. Package a `src` layout project with `smanp.plugins.build.build_plugin`. Inspect the archive, then install it with the exact digest. SMAnp loads an approved installed or embedded archive under a digest-private import name. Calling a Python object directly still runs its code. For unfamiliar packages, use [static review](plugin-review.md). Saving plugin locks in a decision remains a later step.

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
