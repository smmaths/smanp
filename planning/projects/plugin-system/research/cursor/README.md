# SMAnp plugin system: initial proposal

Status: discussion draft, 2026-12-30. Nothing here is approved or implemented. Commands, module names, and file formats are proposals.

## The proposal in brief

A plugin is an ordinary Python package with a `pyproject.toml`. One package can add prioritizers to the Data stage, analyses to the Analysis stage, or both. `smanp plugin build` turns it into a single `.smanpplugin` file that people share like any other file.

- **Calculations are plain Python.** A prioritizer is a class with a `prioritize()` method. An analysis is a class with a `run()` method. Settings and options are dataclasses.
- **Every prioritizer ships its own input editor.** A prioritizer has two required parts: the calculation and a custom PySide6 editor where each view point enters its data on the Data stage. The editor lives in a separate module so calculations still run without Qt. SMAnp supplies reusable controls to keep editors short.
- **Declared inputs drive everything else.** The same declarations produce validation and the CLI description. Analysis options and results can use generated UI or custom widgets.
- **Every prioritizer works in participant surveys.** If its input matches one of the built-in survey types, the HTML survey asks the question itself. Otherwise the plugin supplies a small browser module that collects the same payload.
- **Decisions carry the plugins they use.** Saving a `.smanp` embeds the exact plugin code it depends on and records its version and content hash.
- **A decision keeps its version.** Opening a decision never switches it to newer plugin code. Upgrading is an explicit step with a preview of what changes.
- **Unfamiliar code needs approval before the decision opens.** The app reads plugin metadata without running it. A decision that uses plugins, interpreters, combiners, or helper code this user has not approved stays closed until they approve that code. SMAnp can write a review folder and a prompt for an AI agent to read the source.
- **Agents use the existing commands.** `set-method`, `set-judgment`, `add-analysis`, and `run-analysis` accept plugin IDs. New commands cover discovery, authoring, and management.

## Documents

| Step | Document | Contents |
|---|---|---|
| 1 | [01-architecture-and-user-flows.md](01-architecture-and-user-flows.md) | What exists today, the shape of the system, and how people create, use, and share plugins |
| 1 | [02-embedding-versioning-trust.md](02-embedding-versioning-trust.md) | Embedding in `.smanp` files, versioning, the Awesome scenario, upgrades, and trust |
| 2 | [03-example-data-plugins.md](03-example-data-plugins.md) | Rank-Order Centroid, Revised Simos, MACBETH, and AI Markdown Prioritizer |
| 3 | [04-example-analysis-plugins.md](04-example-analysis-plugins.md) | Leave-One-Out, MACBETH consistency, and Simos ratio sensitivity |
| 4 | [05-cli-and-agents.md](05-cli-and-agents.md) | CLI commands, discovery, errors, and agent workflows |
| 5 | [06-interactions.md](06-interactions.md) | Effects on the rest of SMAnp |
| 6 | [07-python-api.md](07-python-api.md) | Project layout, API sketch, loading, and testing |
| | [08-codex-comparison.md](08-codex-comparison.md) | Where this agrees with and differs from the Codex proposal |

## Terms

| Term | Meaning |
|---|---|
| Plugin | One installable package, such as `acme.best-worst` |
| Prioritizer | A method that turns one view point's judgments for a comparison into local priorities. The code calls this a judgment method. |
| Analysis | A calculation over a decision that returns a result |
| Artifact | One built, immutable `.smanpplugin` file |
| Lock | The list in a decision of the exact artifacts it uses |
| Settings | Per-comparison values shared by all view points, such as a value curve |
| Payload | One view point's judgments for one comparison |
| Editor | The custom widget a prioritizer supplies for entering a payload on the Data stage |

## Decisions needed

Each has a recommendation. The first four shape the rest of the design.

1. ~~Should a decision ever move to a newer plugin version automatically?~~ Decided 2026-12-31: no, not even for patch releases. Opening a file keeps the exact code it was saved with.
2. ~~What happens when the user declines to run embedded code?~~ Decided 2026-12-31: a decision that uses unapproved plugins does not open. The user can review, including with an AI agent, then approve or cancel. Saved priorities still apply later if an approved plugin is missing or cannot run.
3. ~~Should promoted plugins still be embedded in decisions?~~ Decided 2026-12-31: yes, so a recipient on an older SMAnp still has the code.
4. ~~Can an AI agent approve plugin code from the CLI?~~ Decided 2026-12-31: yes, through a separate explicit command that names the artifact's hash, and only after the user asks. The review prompt itself does not approve anything.
5. ~~May plugins depend on other plugins or on outside Python libraries?~~ Decided 2026-12-31: not in the first release. An analysis that needs a prioritizer's code ships in the same package.
6. ~~May an analysis change the decision?~~ Decided 2026-12-31: no. Analyses read the model and can run what-if scenarios. They do not write judgments back.
7. ~~Should a prioritizer be able to define its own group aggregation?~~ Decided 2026-12-31: defer. Synthesis blends one matrix per view point.
8. ~~Are the examples the right ones?~~ Decided 2026-12-31. Prioritizers: Rank-Order Centroid, Revised Simos, MACBETH, and AI Markdown Prioritizer. Analyses: Leave-One-Out, MACBETH consistency, and Simos ratio sensitivity.
9. ~~Should existing interpreter, combiner, and helper code in models need the same approval?~~ Decided 2026-12-31: yes. The same closed-until-approved gate, hash, and AI review folder apply to that code.
10. ~~May a plugin prioritizer opt out of participant surveys?~~ Decided 2026-12-31: no. Every prioritizer must be answerable in the HTML survey.
11. ~~May a survey include browser code from a plugin the sender hasn't approved?~~ Follows from decision 2: no. The sender cannot open the decision, so they cannot export a survey, until those plugins are approved. Participants open the HTML file on a computer that may not have SMAnp.
12. ~~Should interpreters, combiners, and helper code run in a restricted Python interpreter?~~ Deferred 2026-12-31. This is not part of the plugin work. Tracked in [issue #3](https://github.com/smmaths/smanp/issues/3).

## Proposed first release

Included: the two extension points, custom prioritizer editors, survey support for plugin prioritizers, generated and custom analysis UI, per-comparison settings, diagnostics, embedding, exact pinning, a gate that keeps a decision closed until its plugins and any interpreter, combiner, or helper code are approved, an AI review prompt, upgrade with preview and migration, the CLI, an authoring skill, and the examples settled in the review now underway.

Deferred: plugin-to-plugin dependencies, outside libraries, custom aggregation, synthesis or limit-matrix plugins, analyses that write to the model, signing, a central catalog, and sandboxing interpreter, combiner, and helper-code calculations ([issue #3](https://github.com/smmaths/smanp/issues/3)).

## Next steps

The examples are settled. Next is the GitHub issue (step 7), when you ask for it. A likely implementation order after that:

1. Per-decision registry and a public API, with built-ins wrapped behind it and existing tests unchanged.
2. Loader, artifact format, and `smanp plugin` authoring commands.
3. Embedding, locking, trust, and unavailable-plugin handling.
4. Custom prioritizer editors in Data, generated and custom UI in Analysis, plus Configuration → Plugins.
5. Upgrade and migration.
6. Examples, documentation, and an end-to-end trial in which an agent builds a new plugin from the installed docs alone.
