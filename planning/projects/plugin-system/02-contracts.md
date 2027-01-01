# Contracts and workflows

Use [Cursor's Python examples](research/cursor/07-python-api.md), [user flows](research/cursor/01-architecture-and-user-flows.md), [CLI inventory](research/cursor/05-cli-and-agents.md) and [interaction review](research/cursor/06-interactions.md) as detailed design inputs. The following conventions resolve ambiguities across them.

## Researcher-readable plugins

Design for a researcher who knows the method and can read Python but has never worked on SMAnp. They should be able to open the source, find the calculation quickly and compare it with the published method or their own derivation. Apply the same standard to code written by agents.

- Give generated projects and examples a predictable layout. Point from the README to each calculation entry point, its input definition and a worked test case. Keep Qt, surveys and packaging separate from the mathematics.
- Make the path through `prioritize()` or `run()` explicit. Use meaningful names, connect symbols to the reference equations and explain choices that affect results, such as missing values, tie handling and normalization. Identify operations performed by the host.
- Keep routine framework work in the SDK. Avoid making authors trace generated code, decorator chains or several layers of inheritance to understand a formula. Preserve readable Python source in distributed artifacts and review exports.
- Let mathematical complexity determine the structure. A short formula can stay in one function. For a solver, separate and name the objective, constraints and conversion of the solution into scores so each can be reviewed independently.

## First-party parity

Migrate every existing capability. The current IDs remain valid in older models, CLI commands and plans.

| Type | Existing IDs |
|---|---|
| Prioritizers | `pairwise`, `simplified`, `direct`, `ratings`, `ranking`, `ranking-ties` |
| Analyses | `node_sensitivity`, `influence`, `rank_stability_alt`, `monte_carlo`, `structure_summary`, `cohort_perspectives` |

Use identical package layout, manifests, entry points, build and validation tools, loader, per-decision registry, public SDK, UI hooks, CLI discovery and contract tests for both origins. Publish readable source for the shipped examples. If a method needs a host service, expose a documented public API usable by any plugin. Remove hard-coded editor selection and private calculation or analysis paths. Compatibility aliases may translate old IDs and data at the boundary. Temporary adapters cannot satisfy the final migration requirement.

Show official releases as supplied by SMAnp in Configuration and CLI discovery. Manage their availability through application updates. Keep their source inspectable. Follow the [official release policy](01-resolution.md#official-releases) for model storage and update messages.

## Package and host

Use a normal src layout, pyproject.toml entry points, relative internal imports, typed Python classes and dataclasses. Expose smanp.plugin, smanp.plugin.ui and smanp.plugin.testing. Keep implementation modules private. Build a deterministic .smanpplugin source ZIP with a generated manifest, source, license, documentation, cases and resources. No pip, setuptools or pytest required on a recipient's machine.

Each open decision resolves its own catalog. Bind stored IDs such as examples.roc:roc to the locked package. Never fall through to a newer installed version. Reserve smanp and bare IDs. Reject collisions. Import under a private name derived from the full digest, without changing global search paths. Test relative imports, resource access, dataclasses and Qt class lifetimes together. Avoid shared mutable instances across decisions. This separates versions without isolating crashes.

Configuration → Plugins shows Installed and This decision, including use sites, source, status and versions. Offer inspect, install, disable, remove, export and upgrade. Keep linked development folders clearly marked. Explicit reload creates a new digest. Save immutable snapshots, respect redistribution flags and reject conflicting releases known to the local store.

## Data

| Boundary | Contract |
|---|---|
| Identity | Address a judgment by network ID, comparison key and view point ID. Settings belong to the comparison. Never key by display name. |
| Method | Declare allowed comparison kinds, option bounds, input descriptor, data version and editor. Supply deterministic prioritize(payload, ctx). Optional validate, diagnose, repair and migrate hooks. |
| Context | Read-only ordered option records, stable IDs, source, kind, shared settings, inversion and scales. No Qt in calculations. |
| Output | Require exactly the option IDs, finite nonnegative real values and positive finite total. Normalize centrally. Reject invalid output with the responsible capability and location. |
| Progress | A ready method with one option yields 1. An unanswered or explicitly incomplete judgment uses labeled equal weights. Invalid input preserves the last valid value. An unavailable method or failed calculation never becomes an unanswered judgment. |
| UI | The host owns method selection, view points, priority bars and errors. The required Editor builds once, loads without committing, supports preview, drafts, clear, commit and shared settings. Keep drafts across selection changes. Test keyboard, resizing, scrolling and theme changes. |
| Mutation | Revalidate every affected view point on settings or structure changes. Repair only deterministic changes. Mark ambiguous repairs for attention. Require confirmation before destructive method changes or backfill. Removing one view point must preserve shared settings. |

Separate structurally valid input from mathematical infeasibility. Persist a complete but inconsistent MACBETH matrix so its analysis can inspect it. Block dependent synthesis with diagnostics until corrected.

Use [DecisionAPI](../../../smanp/library.py) as the common calculation path. Audit direct lookups in migration, survey responses and analysis. Include decision revision, resolution state and fallback choice in prepared-session keys. Invalidate on rapid consecutive edits even within one second. Advance report freshness on model changes. Respect v2 child feeds over stored judgments and explain ignored data in Data.

## Analysis

Declare Options, applicability, optional synthesizer and method requirements, run(ctx, options) and a JSON result with generated view description. Merge defaults and reject unknown fields. Offer generated forms and result components plus optional custom Qt options and compact or expanded results. Support explicit Run, progress and cancellation. Preserve unavailable instances with an explanation and removal action.

Provide ID-based access to active networks, payloads, settings, diagnostics, priorities, matrices and synthesis. Use the full synthesis path for v1 formulas, v2 feeds and both combine orders. The existing [root analysis context](../../../smanp/analysis/context.py) alone is insufficient. Restrict method-specific helpers to the same package. Scenarios use independent copies, reject empty selections and preserve relative weights. Return finite JSON, with explicit null and reason for undefined statistics. Never persist analysis output or mutate the source during a run.

## Surveys

Extend [survey generation and import](../../../smanp/survey) and the [offline page](../../../smanp/resources/survey/survey.html). Every method must supply either a supported built-in descriptor with matching validation or a bundled survey.js question. Register under the qualified capability ID. Render, save partial drafts, restore, count progress, evaluate and optionally summarize. Use safe text rendering. Export a single offline file with no external requests. List included browser code for the sender. Test offline behavior and prevent a module from accessing other questions where feasible. Sender approval alone cannot guarantee participant safety.

Fingerprint plugin questions with network-aware keys, settings, data version, release and digest. Preserve existing fingerprints for unaffected surveys. On response import compare provenance before applying changes. Use the current approved migration only for supported older schemas after changed-model confirmation. Never execute code supplied by a response. Revalidate migrated answers. Reject unavailable methods and incompatible settings with per-item reasons. AI Markdown accepts participant text only. Test against the current subnetwork and desktop survey workflows before merging.

## CLI and agents

Keep existing positional syntax. Example of the proposed interface:

```sh
smanp plugin inspect roc.smanpplugin
smanp plugin review car.smanp --out car-review
smanp methods car.smanp
smanp describe examples.roc:roc --model car.smanp --comparison 'nc:goal->cars'
smanp set-method car.smanp 'nc:goal->cars' examples.roc:roc
smanp set-judgment car.smanp 'nc:goal->cars' vp_ann --file order.json
smanp priority car.smanp 'nc:goal->cars' --view-point vp_ann --details
```

Use real IDs discovered through list-comparisons. Accept --network consistently. Keep inline JSON, file and stdin mutually exclusive. Describe schemas, examples, requirements, references and output semantics. Mark contributor text as untrusted. Offer settings access, try, analysis views and provenance. Emit stable JSON errors on stderr with code, affected IDs, field path and corrective action. Preserve existing success formats unless extended explicitly.

For open files route AI Markdown reads and conditional writes to the owning window. Reject stale input revisions and never overwrite unsaved edits. Refuse unsupported concurrent writes and unreachable owners. Apply this to file-based writers as well as plugin commands. Update both plan schemas, plan application, design guidance and report prompts together. Report versions, stale scores, unavailable results and fallback use.

Ship guide, examples, new, check, preview, link, unlink and build commands plus the build-smanp-plugin skill. Static check must never import the project. Dynamic checks include author tests, deterministic cases, editor loading and browser verification. Distinguish skipped tests from passed tests. Include SDK resources in every installer.

## Prioritizer operations for external agents

[Parent #5](https://github.com/smmaths/smanp/issues/5) includes the Adams researcher trial. AI Markdown and Adams must use the same public operation mechanism. A researcher declares named reads and writes on the prioritizer with Python decorators, short docstrings, input schemas and examples. Discovery and invocation resolve the approved model release. A package selector must match the active capability. The operation receives a detached comparison context and one viewpoint’s payload. Reads return JSON. Writes return only a replacement judgment. The host owns scope, revision checks, validation, persistence and UI refresh. Trusted Python still runs with the user's permissions.

Generate CLI prompts for one judgment or all eligible outdated judgments of the same method. Treat participant text as data. Use the revision from a fresh read for each write. No automatic AI calls or trust grants. Preserve the manual Adams handoff and legacy Markdown commands and hashes. Never silently substitute newer code for an older embedded release. Use an explicit upgrade to adopt operations.
