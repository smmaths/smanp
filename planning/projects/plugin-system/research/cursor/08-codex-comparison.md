# 8. Comparison with the Codex proposal

I read [the Codex proposal](../codex/README.md) before writing this one.

## Agreement

Both proposals pin exact versions, identify artifacts by digest, resolve plugins per decision, embed used plugins in the `.smanp`, keep trust outside the file, require an explicit upgrade with a preview, keep Qt out of calculations, and reuse existing CLI commands. These look like safe points to settle early.

## Differences

| Topic | Codex | This proposal | Why |
|---|---|---|---|
| Artifact | Archive wrapping a Python wheel | Source zip built by `smanp` | The `.deb` build removes pip and setuptools. |
| Side-by-side versions | Open question, compare processes and qualified imports | Private module name per digest, relative imports enforced | Keeps custom Qt widgets in process with little machinery. |
| Prioritizer editor | A standard form may suffice. Custom widget optional. | A custom editor is required for every prioritizer | Each new method needs an input designed for it. |
| Participant surveys | Reuse survey descriptors and flag desktop-only methods | Every prioritizer answers in surveys, using a built-in input or its own survey module | Methods that can't be surveyed can't collect viewpoints outside the app. |
| API style | Typed base classes and schemas | Base classes with dataclasses that generate schemas, docs, and analysis forms | One declaration for an agent to keep consistent. |
| Unavailable plugin | Block dependent calculations. Snapshots are optional. | Do not open a decision whose plugins are unapproved. After approval, save local priorities for later missing or failed code. | Opening is the moment plugin code would run. |
| Adopted plugins | Retention of old built-ins left open | Stay packaged as plugins under the same ID and remain embedded | One code path, and older SMAnp versions still work. |
| Group aggregation | In the initial scope | Deferred | Synthesis blends cached per-view-point matrices. |
| Plugin dependencies | Supported | Deferred | Avoids a dependency solver in the first release. |
| Lock location | `plugins/lock.json` | Inside `model.json` | One place to read. Either works. |
| CLI | A larger `smanp plugin` family | Fewer commands. `check` combines validation and tests, and `describe` serves built-ins too. | Less for agents to learn. |
| Examples | Point allocation, interval pairwise, interval robustness | Rank-Order Centroid, Revised Simos, MACBETH, AI Markdown Prioritizer, Leave-One-Out, MACBETH consistency, Simos ratio sensitivity | Published elicitation methods, one method whose scores are filled in by an AI agent, and analyses that match those methods. |

## Corrections and additions from reading the code

- Only report commands go through the open window. Other CLI commands use the file directly, so shared on-disk approvals matter more than window routing for now.
- Models can already carry executable Python in interpreters, combiners, and `helper_code`, with no approval step. The same closed-until-approved gate now covers that code.
- `smanp/analysis/context.py` ignores subnetworks, so it can't become the public context unchanged.
- Older SMAnp drops unknown content on save, which is why files with plugins need a new package version.
- Changing a method or an option set leaves stale payloads behind today.

## Ideas carried over from Codex

Recording host and numerical library versions for provenance comes from the Codex proposal and appears here as `saved_with` in the lock. Codex also raises resource limits for long runs. This proposal covers progress and cancellation only, so hard limits remain open.
