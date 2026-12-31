# 7. Python API and packaging

The aim is that an agent writes code it has seen many times before: a `pyproject.toml`, subclasses of a base class, dataclasses, type hints, and plain test functions. Everything public comes from `smanp.plugin` and `smanp.plugin.ui`.

## Project layout

```text
macbeth/
├── pyproject.toml
├── README.md
├── AGENTS.md
├── LICENSE
├── src/macbeth/
│   ├── __init__.py
│   ├── method.py        # calculations, no Qt
│   ├── ui.py            # Qt code: required prioritizer editor
│   ├── survey.js        # required unless the payload uses a built-in survey input
│   └── cases.json       # known-answer cases, shipped in the artifact
└── tests/
    └── test_method.py
```

```toml
[project]
name = "examples-macbeth"
version = "1.0.0"
description = "MACBETH prioritizer"
license = "MIT"
authors = [{name = "Example Author"}]
requires-python = ">=3.11"

[project.entry-points."smanp.prioritizers"]
macbeth = "macbeth.method:Macbeth"

[tool.smanp]
id = "examples.macbeth"
name = "MACBETH"
api = "1.0"
redistributable = true
```

These are standard entry points, so the same project could also be installed with pip in a notebook environment.

## The smallest prioritizer

```python
from smanp.plugin import Prioritizer, inputs

class Inverse(Prioritizer):
    """Lower values get higher priority, in inverse proportion."""

    name = "Inverse proportion"
    payload = inputs.Numbers(above=0)
    editor = "ui:InverseEditor"

    def prioritize(self, payload, ctx):
        return {oid: 1 / value for oid, value in payload.items()}
```

```python
# ui.py
from PySide6.QtWidgets import QFormLayout
from smanp.plugin.ui import Editor, NumberField

class InverseEditor(Editor):
    def build(self):
        form = QFormLayout(self)
        self.fields = {}
        for opt in self.ctx.options:
            box = NumberField(above=0)
            box.edited.connect(self._changed)
            form.addRow(f"Cost of {opt.name}", box)
            self.fields[opt.id] = box

    def load(self, payload):
        for oid, box in self.fields.items():
            box.set_value((payload or {}).get(oid))

    def _changed(self):
        values = {oid: box.value() for oid, box in self.fields.items()}
        if None in values.values():
            self.set_draft(values)        # wait until every field is filled
        else:
            self.commit(values)
```

Those two classes are a complete prioritizer. SMAnp derives validation, the JSON Schema, and normalization from the first. Because `Numbers` is a built-in survey input, the HTML survey can ask the question too. A prioritizer whose payload doesn't fit a built-in input adds a survey module, described below.

## Prioritizer contract

```python
class Prioritizer:
    name: str
    payload: Input                  # required
    Settings: type | None = None    # optional dataclass
    data_version: int = 1
    min_options: int = 2
    max_options: int | None = None
    kinds = ("node_cluster", "clusters")
    editor: str                     # required, "ui:MyEditor", imported only by the desktop app

    def prioritize(self, payload, ctx) -> dict[str, float]: ...

    # Optional
    def validate(self, payload, ctx) -> None: ...          # raise Invalid or Incomplete
    def diagnose(self, payload, ctx) -> list[Diagnostic]: ...
    def repair(self, payload, ctx): ...                    # after options change
    def migrate(self, data, from_version): ...             # settings and payloads, one step
```

The class docstring is the documentation shown to users and agents.

`ctx` is a read-only dataclass with `options` (id, name, description), `option_ids`, `source`, `kind`, `settings`, `inverted`, and `rating_scales`.

| Situation | Behavior |
|---|---|
| No payload | SMAnp returns equal weights without calling the plugin. |
| One option | SMAnp returns 1.0. |
| `validate` raises `Invalid` | The payload is rejected with the message. |
| `validate` raises `Incomplete` | The payload is stored and counts as unanswered. |
| Output has wrong keys, negatives, NaN, or sums to 0 | Error naming the plugin. |
| Valid output | SMAnp normalizes it to sum to 1. |

Methods must be deterministic and must not keep state between calls. AI Markdown Prioritizer stores the scores an agent produced. `prioritize()` returns those cached scores, or equal scores before the first update. It does not call a model.

### Inputs

Inputs describe the payload for validation, the CLI, and surveys. They don't replace the editor.

| Input | Payload | Asked by the survey as |
|---|---|---|
| `inputs.Numbers(minimum, maximum, above, total)` | `{id: number}` | Built-in `numbers` |
| `inputs.Choice(choices)` | `{id: value}` | Built-in `categories` |
| `inputs.Order()` | `[id, …]` | Built-in `order` |
| `inputs.Levels()` | `{id: int}` | Built-in `levels` |
| `inputs.Pairs(steps)` | `{"a|b": number}` | Built-in `pairwise` |
| `inputs.Record(SomeDataclass)` | object | The plugin's survey module |

`payload` may also be a method `describe_input(ctx)` when labels depend on settings. For `Record`, annotate fields with `OptionId` or `PerOption[int]` so schemas, examples, and repair know where option IDs appear.

## Settings and options

Both are dataclasses. `option()` adds labels and limits.

```python
@dataclass
class Options:
    step: int = option(1, label="Step size", minimum=1, maximum=3)
    comparison: ComparisonRef | None = option(None, method="bwm")
```

Supported types: `int`, `float`, `bool`, `str`, `Literal[...]`, `Enum`, lists, and reference types for nodes, alternatives, comparisons, view points, and networks. SMAnp generates the JSON Schema from these. For analyses it also generates the options form. For prioritizers the custom editor edits the settings.

## Analysis contract

```python
class LeaveOneOut(Analysis):
    """How the result changes when each view point is left out."""

    name = "Leave one out"
    Options = Options
    requires_synthesizer = True
    requires_methods = ()           # e.g. ("bwm",) for one in the same plugin
    result_view = "ui:HeatMap"      # optional

    def check(self, ctx) -> str | None:
        if len(ctx.synthesizer.view_points) < 2:
            return "Needs at least two view points."

    def run(self, ctx, options):
        base = ctx.synthesize()
        rows = []
        for vp in ctx.progress(ctx.synthesizer.view_points):
            scores = ctx.scenario().without_view_point(vp).synthesize()
            rows.append({...})
        return {"baseline": base.scores, "rows": rows}

    def view(self, result, expanded=False):
        return [views.Stats(...), views.Table(result["rows"])]
```

### Context

| Member | Gives |
|---|---|
| `ctx.networks`, `ctx.comparisons(method=…)`, `ctx.view_points` | Structure across all active networks |
| `ctx.judgment(cmp, vp)`, `ctx.settings(cmp)` | Raw data |
| `ctx.priorities(cmp, vp)`, `ctx.diagnostics(cmp, vp)` | Computed local results |
| `ctx.method(id)` | The prioritizer instance, for calling its helpers |
| `ctx.synthesizer` | Selected synthesizer, view points, and weights |
| `ctx.synthesize()` | Scores and ranks, as on the Synthesis stage |
| `ctx.matrices(network)` | Unscaled, scaled, and limit matrices with node IDs |
| `ctx.scenario()` | A scratch copy: `set_judgment`, `set_priorities`, `set_settings`, `without_view_point`, `with_weights` |
| `ctx.rng(seed)`, `ctx.progress(iterable)` | Seeded randomness, progress, and cancellation |

Views: `Stats`, `Table`, `Bars` (with optional ranges), `LineChart`, `HeatMap`, `Markdown`. Results must be JSON-serializable. NumPy values are converted automatically.

## Survey module

Required when `payload` isn't one of the built-in survey inputs. The plugin ships `survey.js`, which registers a question type:

```javascript
SMAnpSurvey.register("bwm", {
  render(item, draft, host) { /* draw controls, call host.changed() on edits */ },
  evaluate(item, draft)     { return { payload, done, total }; },
  load(item, payload)       { /* rebuild a draft from a saved answer */ },
  summarize(item, payload)  { /* optional read-only text for review */ }
});
```

`item` carries the options, the comparison's settings, and the wording. The host owns navigation, saving, and the response file. The module returns the same payload the Qt editor produces. `check` confirms the module loads and that each example case survives `load` and `evaluate` unchanged.

## Prioritizer editor

The editor is required. It is an ordinary `QWidget` subclass, so any PySide6 layout, painting, or Matplotlib canvas works.

```python
class Editor(QWidget):
    # Provided by SMAnp
    ctx            # options, source, settings, and the current view point
    theme          # colors for the light or dark theme
    method         # the prioritizer instance, for calling its helpers

    def commit(self, payload) -> bool: ...          # validate and save this view point's data
    def commit_settings(self, settings) -> bool: ...  # save settings shared by all view points
    def clear(self) -> None: ...                    # mark this view point unanswered
    def set_draft(self, draft) -> None: ...         # keep unfinished input across view point switches
    def preview(self, payload) -> dict[str, float]: ...  # priorities without saving

    # Implemented by the plugin
    def build(self) -> None: ...                    # create child widgets once
    def load(self, payload) -> None: ...            # show a draft or payload, or None when unanswered

    # Optional
    def on_result(self, priorities, diagnostics) -> None: ...
    def on_theme_changed(self) -> None: ...
```

- SMAnp creates the editor for one comparison and one view point, calls `build()`, then `load()`. Calls to `commit()` during `load()` are ignored, so loading never rewrites data.
- `commit()` returns `False` for invalid input and SMAnp shows the reason under the editor. After a successful commit SMAnp recalculates priorities and marks the decision changed.
- SMAnp keeps ownership of the surrounding pane: the title, method pill, view point picker, and priority bars.
- `smanp.plugin.ui` offers reusable controls styled like the built-in editors, such as number fields, 1–9 scales, Likert cells, and drag-to-rank lists. Using them is optional.
- Naming the class by string keeps Qt out of headless runs. `check` fails if the editor is missing or isn't an `Editor` subclass.

## Custom analysis UI

Optional. A custom result view subclasses `ResultView` and implements `show_result(result, expanded)`. A custom options widget follows the same pattern as `Editor`. The app's tables, score bars, and form helpers are available from `smanp.plugin.ui`.

## Loading several versions at once

Python normally holds one copy of a module name per process. SMAnp avoids that by importing each artifact under a private name derived from its digest, such as `_smanp_plugins.p_9f2c…`, using `importlib`. Entry point `best_worst.method:BestWorst` is mapped onto that name.

This works when modules inside the plugin use relative imports (`from .solver import solve`). `smanp plugin check` rejects absolute self-imports and explains the fix. I confirmed the basic mechanism with a two-version toy package. A fuller prototype should cover dataclasses, pickling, `importlib.resources`, and Qt classes.

The same mechanism gives reload during development: each reload is a new digest. The alternative, a separate process per version, isolates crashes but makes custom Qt widgets and fast repeated calls much harder.

## Artifact format

A `.smanpplugin` is a zip written by `smanp plugin build` using only the standard library:

```text
manifest.json     # generated: id, version, api, entry points, names, schemas, data versions
LICENSE
README.md
best_worst/…      # source and data files
```

The manifest is generated at build time by inspecting the classes, so users never maintain it by hand and recipients can read it without running code. File order and timestamps are fixed. The digest is computed over file names and contents, so recompressing doesn't change it.

Allowed imports are the standard library, `smanp.plugin`, and the libraries SMAnp bundles: NumPy, SciPy, pandas, scikit-learn, Matplotlib, and PySide6 in UI modules. Small pure-Python helpers can be copied into the package. `check` flags anything else, including imports of SMAnp internals.

## Testing support

- **Cases file.** `cases.json` holds inputs and expected outputs. It serves as tests, as examples for `describe`, and as the runtime self-check.
- **Contract tests** run automatically in `check`: output validity, determinism, JSON round trips, option reordering, no Qt import in calculation modules, and migrations from stored samples.
- **Helpers** in `smanp.plugin.testing`: `run_prioritizer(Method, payload, options=3)`, `sample_decision()`, `run_analysis(Type, decision)`.
- `check` runs plain `test_*` functions with `assert` itself, and the same files run under pytest for authors who have it.
- **Editor tests** run offscreen. `check` builds every editor empty and with each case's payload, in light and dark themes, and confirms that loading doesn't alter the payload. Authors add interaction tests with `drive_editor(Method, options=3)`, which returns the widget and the payloads it committed.
- `--screenshot` renders each editor so an agent can look at it.

## Inside SMAnp

```text
smanp/plugin/          public API (api.py, inputs.py, views.py, ui.py, testing.py)
smanp/plugins/         host internals: manifest, artifact, store, loader, resolver, trust, upgrade, adapters
smanp/ui/plugins/      editor host, generated analysis forms and views, plugin manager, review dialog
```

Two similar names may confuse. `smanp.sdk` for the public side is an alternative.
