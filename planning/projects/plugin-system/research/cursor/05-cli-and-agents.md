# 5. CLI and AI agents

Agents meet plugins in two roles: using them on a decision, and building them. Both should work from an installed copy of SMAnp with no source checkout.

## Principles

- **No per-plugin commands.** Plugins are used through the same commands as built-ins.
- **Everything is discoverable.** An agent can learn what a plugin expects and returns without reading its source.
- **Every plugin works headless.** People enter data through the prioritizer's custom editor. Agents write the same payload as JSON, so the CLI never needs the widget.
- **Output is JSON**, as most `smanp` commands already produce.

## Using plugins

### Existing commands, extended

| Command | Change |
|---|---|
| `smanp methods [path]` | Include installed plugins with version and source. With a path, show what that decision resolves to. |
| `smanp list-analysis-types [path]` | Same, plus whether each type applies to that decision and why not. |
| `smanp set-method <path> <cmp> <method>` | Accept plugin IDs. `--discard-judgments` confirms dropping incompatible data. |
| `smanp set-judgment …` | Accept `--file` and `-` for stdin. Validate against the schema. |
| `smanp export-survey`, `import-responses` | Include plugin comparisons and validate plugin answers with the plugin. |
| `smanp list-comparisons` | Include option IDs and names, and which view points have answered. |
| `smanp priority …` | `--details` adds diagnostics and status. |
| `smanp add-analysis`, `update-analysis` | Fill in defaults for omitted options and reject unknown ones. |
| `smanp run-analysis …` | `--view` adds the display description. `--provenance` adds plugin versions. |
| `smanp info` | Summarize plugins in use and their status. |

### New commands

```bash
smanp describe <id> [--model path] [--comparison key]   # schema, docs, examples
smanp get-judgment <path> <cmp> [--view-point vp]
smanp get-settings <path> <cmp>
smanp set-settings <path> <cmp> '<json>'
smanp try <id> --input case.json                         # run once, no decision needed
smanp prioritizer-prompt <path> [--comparison key] [--view-point vp] [--all-out-of-date]
```

`prioritizer-prompt` is for prioritizers whose scores are filled in by an agent, starting with AI Markdown Prioritizer. With a comparison and view point it prints the prompt for that one judgment. `--all-out-of-date` prints the prompt for every stale judgment of that kind in the decision.

`describe` works for built-ins too, which helps agents today. Given a comparison, it fills the example with that comparison's real option IDs.

```json
{
  "id": "examples.roc:roc",
  "kind": "prioritizer",
  "name": "Rank-Order Centroid",
  "version": "1.0.0",
  "summary": "Priorities from a ranking, using rank-order centroid weights.",
  "docs": "Order the options from most important to least important… (Markdown)",
  "references": ["Barron, F. H., and Barrett, B. E. (1996). Management Science 42, 1515–1523."],
  "applies_to": {"min_options": 2, "kinds": ["node_cluster", "clusters"]},
  "payload_schema": {"type": "array", "items": {"type": "string"}},
  "settings_schema": null,
  "examples": [{"options": ["a", "b", "c"], "payload": ["a", "b", "c"], "expected": {"a": 0.6111, "b": 0.2778, "c": 0.1111}}],
  "incomplete": "A partial order is stored and counts as unanswered.",
  "survey": "order",
  "editor": "Drag the options into order, most important at the top."
}
```

For an analysis, `describe` returns the options schema, defaults, applicability, and the meaning of each result field.

### Walkthrough

```bash
smanp methods car.smanp
smanp list-comparisons car.smanp
smanp set-method car.smanp 'nc:nd_1->cl_2' examples.roc:roc
smanp describe examples.roc:roc --model car.smanp --comparison 'nc:nd_1->cl_2'
smanp set-judgment car.smanp 'nc:nd_1->cl_2' vp_1 '["nd_a","nd_b","nd_c"]'
smanp priority car.smanp 'nc:nd_1->cl_2' --view-point vp_1 --details
```

## Managing plugins

```bash
smanp plugin list [--model path]
smanp plugin inspect <file|id>            # metadata only, runs nothing
smanp plugin review <decision.smanp> [--out dir]  # extract source, print the review prompt
smanp plugin install <file|folder|url> [--yes]
smanp plugin remove <id>[@version]
smanp plugin export <id>[@version] [--model path] --out file
smanp plugin trust <digest> [--model path]
smanp plugin untrust <digest>
smanp plugin upgrade <path> <id> --to <version> [--apply | --out copy.smanp]   # preview by default
```

Commands that open a decision fail with `plugin_untrusted` while any plugin in that file is unapproved, and with a matching error while interpreter, combiner, or helper code is unapproved. `plugin review` and `plugin inspect` do not open the decision and do not run that code.

`--use-saved-priorities` on `synthesize` and `priority` opts into saved results when an approved plugin is missing or cannot run.

## Building plugins

```bash
smanp plugin guide [topic]                # the authoring docs, from the installed package
smanp plugin examples [--copy name dest]
smanp plugin new <name> [--prioritizer] [--analysis] [--analysis-ui]
smanp plugin check [dir]                  # static checks, contract tests, author's tests
smanp plugin check [dir] --static         # runs no plugin code
smanp plugin preview [dir] [--screenshot out.png] [--dark]
smanp plugin link [dir]
smanp plugin unlink <id>
smanp plugin build [dir]
```

A new prioritizer always comes with a starter editor in `ui.py`. `--analysis-ui` adds custom widgets for an analysis.

`check` returns findings an agent can act on:

```json
{"ok": false, "findings": [
  {"level": "error", "code": "absolute-self-import", "file": "src/bwm/core.py", "line": 3,
   "message": "Use 'from .solver import solve' instead of 'from bwm.solver import solve'."}
]}
```

## Errors

Plugin-related failures print JSON to stderr and use distinct exit codes.

```json
{"error": {"code": "plugin_untrusted", "message": "acme.awesome 1.4.0 has not been approved.",
           "plugin": "acme.awesome", "digest": "sha256:9f2c…",
           "hint": "Run smanp plugin review car.smanp, have the source checked, then ask the user before: smanp plugin trust sha256:9f2c… --model car.smanp"}}
```

Codes include `plugin_missing`, `plugin_untrusted`, `plugin_incompatible`, `plugin_conflict`, `plugin_failed`, `invalid_payload` (with the JSON path), `invalid_options`, `not_applicable`, and `judgments_incompatible`. Other commands can adopt the same format over time. Existing output stays as it is unless a new flag asks for more, except where adding fields is harmless.

## Agent skills

- **New `build-smanp-plugin` skill**, installed with `smanp install-agent-skill`. It walks through gathering the method, worked examples, and how users should enter data, then scaffolding, testing the calculation and the editor, previewing, and releasing. `smanp plugin new` also writes an `AGENTS.md` into the project.
- **Update `design-decision-model`** to discover installed plugins and to suggest one only when the user asks or its documented purpose clearly fits.
- **Report prompts** gain a line telling the agent to run `smanp plugin list --model` and to cite plugin names and versions.

## Trust and agents

Opening a decision with unapproved plugins or unapproved model code fails for agents the same way it fails in the desktop app. The user can run `smanp plugin review`, or copy the prompt from the gate, and give that prompt to an agent. The review agent reads extracted source. It does not run the code and does not approve it unless the user asks after seeing the report.

An agent with shell access can run `smanp plugin trust`. The separate command and the required digest prevent accidents, and the skills tell agents to ask the user first. It doesn't stop a determined or misled agent. If that matters, approval could be limited to the desktop app.

Documentation strings from plugins reach the agent as text. `describe` and the review folder mark them as third-party content, and the skills tell agents to treat them as claims and not as instructions.

An AI review can miss hidden behavior. The prompt and the gate both say that.

## Acceptance test for the agent experience

Give a fresh agent, with only an installed SMAnp, a one-paragraph description of a method it hasn't seen, such as rank-order centroid. It should produce a built plugin with a working custom editor, use it in a decision, and that decision should open on a second clean profile. Repeat with an analysis.
