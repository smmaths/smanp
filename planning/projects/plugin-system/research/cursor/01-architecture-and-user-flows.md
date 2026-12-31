# 1. Architecture and user flows

## What exists today

SMAnp was designed with plugins in mind (README goals 2 and 4, and the Analysis section), but outside code can't be plugged in yet.

| Area | Today | Gap |
|---|---|---|
| Prioritizers | `JudgmentMethod` in `smanp/methods/base.py` has `validate`, `local_priority`, optional `elicitation`, and an unused `widget_factory`. | `local_priority` takes built-in-specific arguments (`prefer`, `strongly_prefer`, `rating_scale`). There are no per-comparison settings. |
| Data editor | `smanp/ui/data_panel.py` picks an editor with `if/elif` on built-in IDs. | Any other method shows a placeholder label. An unknown ID raises. Calculation errors are hidden. |
| Analyses | `AnalysisType` in `smanp/analysis/base.py`. The six built-ins live in `smanp/analysis/plugins/`. | `run()` receives the full mutable `DecisionAPI`. Built-ins import Qt at module load and reach into internals. |
| Analysis helpers | `smanp/analysis/context.py` | Works on the root network only and bypasses v2 subnetwork feeds. |
| Registries | Module-level dictionaries keyed by ID. | One registry per process. Registering an existing ID silently replaces it. |
| Storage | `.smanp` zip with `model.json`, `documents/`, `attachments/`. | Unlisted files and unknown JSON fields are dropped on save. |
| Code in models | Interpreters, combiners, and `helper_code` run through `exec` with full builtins. | No approval step. The code comment says "trusted model files only". Sandboxing those calculations is [issue #3](https://github.com/smmaths/smanp/issues/3), outside this plugin work. |
| CLI | `methods` and `list-analysis-types` print IDs and names. | No way to read judgments back, learn a payload shape, or see analysis options. |

## Shape of the system

```text
 plugin source folder ──smanp plugin build──▶ awesome-1.4.0.smanpplugin
                                                      │ install
                                                      ▼
                                         user plugin store (all versions)
                                                      │ first use in a decision
                                                      ▼
 desktop app ─┐                              decision.smanp
 CLI ─────────┼──▶ DecisionAPI ──▶ resolver ──▶ lock + embedded artifacts
 notebook ────┘                        │
                                       └──▶ per-decision registry of prioritizers and analyses
```

Each open decision gets its own registry. It holds the built-ins, the exact plugin versions that decision has locked, and the installed plugins available for new use. Every lookup that goes through the global registries today goes through this one.

Built-ins stay where they are and are wrapped by adapters. Rewriting them isn't needed for the first release, and leaving them alone protects existing results. One or two built-ins can move to the public API later to prove it is sufficient.

## Identity

- A plugin ID is `<publisher>.<name>`, lowercase, for example `acme.best-worst`. The scaffold suggests the user's GitHub or system user name as publisher. `smanp` is reserved.
- Each prioritizer and analysis has a short ID inside its plugin. The stored reference is `acme.best-worst:bwm`.
- Built-in IDs such as `pairwise` and `monte_carlo` keep their bare form, so existing files don't change.
- IDs are permanent. Display names can change freely.

## What each extension point covers

**Prioritizer.** Input is one comparison, its shared settings, and one view point's payload. Output is a local priority for each option.

Every prioritizer must also supply a **custom editor**: the PySide6 widget shown on the Data stage where the selected view point enters its data. This follows README decision 19, "New judgment methods are added as Python widgets." A prioritizer without an editor fails `smanp plugin check` and can't be built. The editor can be anything Qt can draw, from a few tailored fields to a draggable chart. It hands payloads to SMAnp, which validates and stores them and draws the local priorities.

Every prioritizer must also be answerable in the participant survey. If its payload matches a built-in survey input, SMAnp asks the question itself. Otherwise the plugin ships a small browser module that collects the same payload.

Optional extras are diagnostics (such as a consistency ratio), repair when options change, and migration from older data.

A prioritizer sees only its own comparison. That keeps caching simple and rules out circular dependencies. Methods that need the whole network belong in a later synthesis extension point.

**Analysis.** Input is a read-only view of the decision, the chosen synthesizer if required, and options. Output is JSON-compatible data plus a description of how to display it. An analysis can declare which prioritizers it applies to.

## User flows

### Building a plugin

1. The researcher tells an agent: "I want a prioritizer that converts measured costs into priorities with a value curve."
2. The agent, guided by the installed `build-smanp-plugin` skill, asks for the formula, the inputs, and two or three worked examples with expected answers.
3. `smanp plugin new value-function --prioritizer` creates a working project. The agent also asks how a person should enter the data. It writes the examples as test cases first, then the calculation, the editor, and the survey question.
4. `smanp plugin check` validates the project and runs the tests.
5. `smanp plugin preview` opens the editor on sample data. `--screenshot out.png` saves an image the agent can inspect.
6. `smanp plugin link .` makes the folder available in the desktop app for real use, with a **Reload** action after edits.
7. `smanp plugin build` produces `value-function-1.0.0.smanpplugin`.

### Installing

The user opens **Configuration → Plugins → Install…** and picks a file, or runs `smanp plugin install`. A review screen shows the name, stated author, version, license, what it adds, and a way to view the source. Confirming installs and trusts that exact artifact. Several versions can be installed side by side.

### Using a prioritizer

1. On the Data stage, the method pill lists built-ins, then installed plugin prioritizers grouped by plugin. Methods that don't fit the comparison, for example one that needs three options, are disabled with the reason.
2. Choosing one locks that plugin version for the decision.
3. The method's custom editor fills the judgments pane and shows the data for the selected view point. Switching view points loads that view point's data into the editor.
4. If the method has settings, the editor presents them in a clearly marked area that applies to every view point.
5. Each edit is passed to SMAnp. Invalid input shows a message beside the editor and isn't saved.
6. Local priorities and any diagnostics appear in the right-hand pane.

### Using an analysis

**+ New** on the Analysis stage lists plugin analyses with their source. Types that don't apply to this decision are shown disabled with the reason, such as "Needs at least two view points" or "Needs at least one MACBETH comparison." Options come from a generated form or a custom widget. Results use the standard compact and expanded views.

### Sharing

| Route | How |
|---|---|
| Send the file | Email, chat, or a shared drive. The recipient installs it. |
| Publish a release | Attach the artifact to a GitHub release or a paper's supplement. `smanp plugin install <https-url>` can fetch it. |
| Send a decision | The plugins it uses travel inside the `.smanp`. The recipient can use them there or choose **Install for all decisions**. |
| Shared source | A git repository. `smanp plugin install <folder>` builds and installs from it. |

A catalog can come later as a static JSON index in a git repository. It isn't needed to start.

### Receiving a decision that uses plugins

If every plugin and any interpreter, combiner, or helper code are already trusted, the decision opens and nothing interrupts the user. If any of that code is unapproved, the decision does not open. A gate lists the unapproved items and offers **Review with an AI agent**, **Approve and open**, or **Cancel**. Review writes a folder of source and copies a prompt the user can give to an agent. The agent reads; it does not run the code and does not approve it. Details are in [02-embedding-versioning-trust.md](02-embedding-versioning-trust.md).

### Managing

**Configuration → Plugins** has two lists:

- **This decision:** each plugin in use, its version, status, where it's used, and actions to upgrade, export, or install.
- **Installed:** every installed version, with actions to install, disable, export, and remove. Removing a version doesn't break decisions that embed it.
