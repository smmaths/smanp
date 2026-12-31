# Saint Martin ANP plugin architecture

**Status** — Codex discussion proposal for independent review. No API, command, file format or release scope below has been approved. The examples are candidates for design work. This is the first step toward a GitHub issue.

A researcher should be able to describe a mathematical method to an AI agent, test the implementation against known answers, use it in the desktop app, and send a colleague a decision containing the implementation. The colleague should be able to tell which mathematics produced the results and choose whether to run the code.

**Opening an existing decision must never silently change its mathematics.** Use that rule to evaluate the rest of this proposal.

## What exists today

| Code | Starting point and gap |
|---|---|
| [JudgmentMethod](../../../../../smanp/methods/base.py) and [Data panel](../../../../../smanp/ui/data_panel.py) | Methods validate payloads, calculate local priorities and optionally describe survey inputs. The method picker uses the registry, but editor selection branches on built-in IDs. Wire up a real editor factory. |
| [AnalysisType](../../../../../smanp/analysis/base.py) and [Analysis panel](../../../../../smanp/ui/analysis_panel.py) | Analyses already provide options, JSON results and compact or expanded Qt views. Define a supported public context in place of unrestricted reliance on application internals. |
| [Method registry](../../../../../smanp/methods/registry.py) and [analysis registry](../../../../../smanp/analysis/registry.py) | Both use process-wide dictionaries keyed by ID. Registration can overwrite an existing entry. Resolve implementations separately for each open decision. |
| [DecisionAPI](../../../../../smanp/library.py), [CLI](../../../../../smanp/cli/main.py) and [window bridge](../../../../../smanp/ui/ipc_bridge.py) | The desktop and CLI share operations. Commands targeting an open model must use that window's resolved plugins. |
| [Package storage](../../../../../smanp/storage/package.py) | A .smanp file is a ZIP with model.json, documents and attachments. Extend the reader, writer and migrations to preserve plugin records and embedded artifacts. |
| [Synthesis](../../../../../smanp/synthesis/engine.py) and [aggregation](../../../../../smanp/methods/aggregation.py) | Check every path from raw data to local and group priorities, including prepared calculations. Changing the Data editor alone cannot establish mathematical support. |

## User journeys

### Create and share

1. The researcher asks an agent to implement a method. The installed CLI supplies SDK documentation, examples, type definitions, templates and test helpers. A source checkout of SMAnp should be unnecessary.
2. The agent generates a normal Python project, writes calculation tests with the researcher, then implements the method. A standard form may suffice. A custom widget is optional.
3. The researcher previews the editor and results in a disposable decision. The agent tests headless operation and checks a package round trip.
4. The author builds a single versioned .smanpplugin file. They can distribute it through a release page, shared folder, email or paper supplement. A central marketplace can wait.

### Install and use

Add **Configuration → Plugins** with Installed, Current decision and Development views. Show identity, publisher claim, version, source, trust, capabilities and decisions using the plugin where known. Support inspecting, installing, enabling, disabling, exporting and removing versions. Warn before removing a version in use. Keep development folders separate from immutable releases.

An enabled prioritizer appears in the existing Data method picker. Show its source and version in details. Changing methods affects all view points for that comparison. Preview any incompatible judgments before changing or discarding them. An analysis appears in New analysis alongside built-ins. Explain missing prerequisites such as a required method or synthesizer.

### Receive a decision

Read metadata without importing Python. Show the required versions and which are available, embedded, untrusted, missing or incompatible. Let the recipient inspect the model immediately. Offer to trust an exact artifact for this decision, locate another copy, or continue with limited functionality. Installing it for other decisions is a separate action.

Preserve unknown payloads, options and embedded files when saving a copy. Display raw data and existing reports. Allow independent operations, but block calculations that depend on unresolved methods with an actionable explanation. Never substitute uniform priorities. Distinguish unavailable code from missing judgments handled by a working method.

## One package, two kinds of extension

A package can contribute several prioritizers and analyses together. Give it a permanent namespaced ID such as `org.example.awesome`. Give each contribution a stable local ID such as `pairwise`. Store qualified references such as `org.example.awesome:pairwise`. Labels and publisher names may change. Reject collisions and reserve aliases for legacy built-in IDs.

Use standard Python packages, pyproject.toml, typed abstract base classes, JSON-compatible data, NumPy, optional PySide6 views and pytest. Publish the supported surface under a module such as `smanp.plugins`. Keep Qt imports out of headless calculation paths. Move built-ins onto the same contracts incrementally and preserve old model behavior with regression tests.

### Prioritizer contract

The smallest useful implementation declares metadata and a versioned input schema, validates one view point's judgments for a comparison, and returns local priorities keyed by stable option IDs. The host supplies ordered IDs, labels, comparison settings and relevant rating scales. Define how missing, partial and invalid inputs differ. Check output keys, finiteness, nonnegativity and normalization centrally. Agree on tolerances and handling of zero totals before implementation.

Optional hooks provide diagnostics, group aggregation, survey descriptors, migrations and custom editors. Specify whether aggregation combines judgments before prioritization or combines individual priority vectors afterward. Document view point weights and missing responses. Report unsupported combinations explicitly.

Generate simple editors from standard input descriptors. For complex interactions, let authors provide a PySide6 widget receiving context, current data and a change callback. The host owns validation, persistence, change notifications and recalculation. Define handling for option insertion, deletion and reordering. Reuse the [survey descriptors](../../../../../docs/participant-surveys.md) where possible and flag desktop-only methods before survey export.

**Scope question** — Support local priorities plus group aggregation and diagnostics initially. Should a method also be able to read other comparisons or change supermatrix construction? That introduces dependency cycles, invalidation and order-of-evaluation questions. Consider a separate future synthesis interface for network-wide algorithms, interpreters and combiners.

### Analysis contract

Declare defaults, an options schema, validation, applicability and a calculation returning versioned JSON results. An analysis can target specific prioritizers or work across methods. Applicability may depend on the current network, comparison, view points, synthesizer or available matrices. Explain failures in both CLI and GUI.

Supply a documented read-only context for inspecting judgments, resolving IDs, obtaining matrices and running temporary synthesis scenarios. Keep experimental changes out of the user's decision. Support standard tables, charts, heat maps, summaries and Markdown, with optional custom settings and compact or expanded result widgets. Reports and agents must be able to interpret the output without rendering Qt. Consider progress, cancellation, deterministic random seeds and resource limits for long runs.

## Distribution, embedding and trust

Proposed archive contents include a generated manifest, a pure-Python wheel, license, README and optional documentation, examples and tests. Use standard Python entry points to identify implementations. Read declarative metadata before loading any entry point. Start with packages compatible with the application's bundled interpreter and libraries. Defer arbitrary dependency installation and native extensions.

Embed exact redistributable third-party artifacts used by the model by default, including required plugin dependencies. Exclude unused installations. Allow reference-only distribution for size or licensing reasons and show the recipient what to obtain. For development folders, build a frozen artifact before sharing. Decide how to retain historical built-in implementations without embedding the application itself.

Illustrative decision layout:

```text
MyDecision.smanp
├── model.json
├── documents/
├── attachments/
└── plugins/
    ├── lock.json
    └── org.example.awesome/
        └── 1.4.0.smanpplugin
```

The lock records exact package versions, artifact digests, required capabilities, dependencies and embedded locations where present. Store schema versions beside the associated data. Track host and numerical library versions for provenance. Pinning plugin code alone cannot guarantee identical numerical results across environments.

Treat plugins as executable Python. An artifact digest identifies bytes and cannot establish publisher trust. Do not inherit trust from a model, manifest, plugin name or agent instructions. Validate archive paths, sizes and contents before extraction. Keep approval outside the decision file. Require explicit approval for unfamiliar code before importing, testing, previewing or migrating it. Noninteractive commands should report unresolved trust and stop before execution. Treat author-supplied guidance as external content.

Custom in-process Qt code has the application's privileges. A read-only context is an API convention, not a security boundary. Separate processes can isolate crashes and imports. Sandboxing untrusted code would require additional design.

## Versioning and the Awesome case

Track the host application release, supported plugin API range, plugin release and each capability's persisted data schema separately. Record the exact artifact digest even when semantic versions match. Two releases can accept identical data and produce different priorities.

Suppose a decision uses **Awesome 1.4**. Saint Martin ANP later ships **Awesome 2.0** with a revised algorithm.

1. Keep Awesome's permanent package and capability IDs when it becomes built-in. New decisions can default to 2.0.
2. For the old decision, look for a trusted exact 1.4 artifact compatible with the running host. Otherwise inspect the embedded copy and request trust if necessary. A same-version digest mismatch is a conflict.
3. If 1.4 is absent or cannot run, offer to locate it or explicitly migrate a copy. Keep affected operations disabled until resolved. Never choose 2.0 merely because it ships with the app.
4. Allow both decisions to be open simultaneously. Initially require one version of a package per decision. Diagnose incompatible dependency requirements before activation.
5. Installing 2.0 leaves all existing decisions unchanged. An upgrade preview lists affected comparisons, view points, analyses and synthesizers. Run both versions when possible and show changes in priorities and rank. Mark comparisons unavailable if the old version cannot run.
6. Migrate a copy transactionally, validate migrated data, record old and new versions, update the lock and invalidate affected calculations and report freshness. Preserve the original on failure or cancellation.

**Engineering risk** — Per-decision registries alone cannot isolate packages imported under the same Python module name. Prototype two windows running different Awesome versions, including custom widgets and imports. Compare a process per decision with version-qualified imports and their restrictions. Verify CLI routing before committing to the loader design.

**Optional archival feature** — Store explicitly labeled snapshots of prior results with inputs, version provenance and timestamps. Show them as historical when code is unavailable or inputs have changed. Current analysis results are transient, so this requires a deliberate storage decision.

## CLI and AI development

Proposed commands, not currently implemented:

```bash
smanp plugin sdk
smanp plugin create awesome --type prioritizer
smanp plugin validate .
smanp plugin test .
smanp plugin preview .
smanp plugin build .
smanp plugin inspect Awesome-1.4.0.smanpplugin --json
smanp plugin install Awesome-1.4.0.smanpplugin
smanp plugin list --model decision.smanp --json
smanp plugin requirements decision.smanp --json
smanp plugin check decision.smanp --json
smanp plugin describe org.example.awesome:pairwise --json
smanp plugin test-prioritizer org.example.awesome:pairwise --input judgments.json
```

Also support listing versions, exporting, removing and previewing decision upgrades. Separate static validation from tests that execute code. Supply stable error codes, structured diagnostics and noninteractive operation. Discovery should expose schemas, valid examples, mathematical assumptions, missing-data rules, supported surveys, limitations, applicability and result meanings.

Generate a conventional project with pyproject.toml, README, license, AGENTS.md, src/awesome, tests and examples. Include a working minimal plugin. Agents should use ordinary judgment, synthesis and analysis commands with qualified IDs. Extend model plans, validation and imports to use the same resolver. Avoid bespoke CLI code per plugin.

## Four candidate teaching examples

| Candidate | Research task | What to demonstrate |
|---|---|---|
| Point Allocation | Divide 100 points among options | Standard form and optional interactive budget editor. A 50/30/20 allocation yields 0.5/0.3/0.2. Reject overspending and define draft handling. |
| Interval Pairwise Comparisons | Enter lower and upper bounds for relative preferences | Custom Qt editor, reciprocal bounds, incomplete data and a documented rule for deriving a priority vector. Choose the mathematical rule during example design. |
| Interval Robustness | Explore how allowed judgments affect rankings | Method-specific applicability, seeded scenarios and machine-readable uncertainty summaries. Distinguish sampled outcomes from proven bounds. |
| Leave-One-Out Analysis | Omit each view point in turn and compare rankings | General analysis using temporary synthesis, renormalized weights and rank changes. Explain the single-view-point case. |

Distribute the examples independently of the source tree. Test both a package containing a method and its analysis and an analysis depending on another package. Include known-answer fixtures, example decisions and CLI transcripts.

## Review and implementation sequence

1. Review these choices independently. Identify alternatives, counterexamples and decisions requiring the project owner's input.
2. Design the two data examples and specify expected mathematical results.
3. Design the two analysis examples and specify expected results and applicability.
4. Walk through an agent-only workflow from scaffolding to sharing and reopening on a clean installation.
5. Check interactions with plans, surveys, imports, reports, themes, configuration, open-window IPC, packaged runtimes and legacy models.
6. Simplify the Python API using feedback from implementing minimal prototypes. Resolve version isolation, dependency and trust questions.
7. Draft a GitHub issue with scope, exclusions, milestones and measurable acceptance criteria.
8. Refine the issue with the project owner.
9. Implement in tested increments. Supply installable example archives, old and new Awesome versions, migration fixtures, sample decisions and repeatable test commands.

### Questions for the next reviewer

- Where would a new mathematical method exceed the proposed prioritizer contract? Which extensions deserve a first-release API?
- Can an agent create a useful plugin using only installed documentation? What could the host generate or validate automatically?
- How should the host preserve an older built-in algorithm after promotion or retirement? What compatibility period can the project maintain?
- Which process model supports simultaneous versions and custom Qt editors on all three packaged platforms?
- How should the user distinguish an untrusted artifact, a missing dependency and an unsupported host API? Which operations remain safe in each case?
- What changes if a plugin cannot be redistributed, depends on external libraries or requires a second plugin at a conflicting version?
- Which parts should be deferred to make the first release small enough to maintain?

A strong end-to-end acceptance test would open an old decision with embedded Awesome 1.4 beside a new decision using bundled 2.0, verify distinct known answers through both CLI and GUI, refuse unapproved code, preserve data on a limited-mode save, and demonstrate both a successful upgrade and a failed migration that leaves the original intact.
