# C2 — Per-decision catalogs

[Issue #13](https://github.com/smmaths/smanp/issues/13) · [Contracts](02-contracts.md#package-and-host) · [A1 baseline](A1-baseline.md) · [C1 SDK](C1-sdk.md)

Each open decision now owns a [catalog](../../../smanp/catalog.py). The catalog snapshots the six prioritizer and six analysis legacy IDs as aliases, pins exact package releases, and binds only explicitly supplied trusted classes. Lookups in calculations, migration, survey import, analyses, the desktop and the CLI go through that catalog. C2 does not import plugin packages. [C3](04-issue-breakdown.md) supplies verified factories after [B3](B3-enforcement.md) approval.

## Resolution

- Qualified IDs use `package:local`. Bare IDs and the `smanp` namespace stay reserved for the current aliases and official identity.
- A decision may pin a release without binding it. Lookups for that package then fail as unavailable. They never fall through to another installed version.
- Binding a conflicting version, digest or capability ID is rejected. Two decisions can bind different releases of the same package and compute different answers in one process.
- Package loading pins inspected locks before [legacy migration](../../../smanp/model/migrate.py). Binding still waits for the loader.
- Prepared synthesis keys include the catalog revision so a later bind or reopen cannot reuse a stale session.

## Temporary adapters

These adapters keep the current Data, survey and analysis hosts working until first-party migration. They do not satisfy [parity](02-contracts.md#first-party-parity).

| Adapter | Role | Retirement |
|---|---|---|
| Legacy aliases | Current prioritizer and analysis classes remain registered under their historical IDs so A1 models, surveys and CLI commands keep working. | Replace with first-party plugin implementations in D4 and E2. Keep the same IDs as aliases at the boundary. |
| `LocalMethod` | Bridges a public `Prioritizer` to the existing `JudgmentMethod` calls. Numeric `inputs.Numbers` payloads can already appear in surveys. Custom editors and non-numeric survey modules remain placeholders. | D1 hosts custom editors. D4 moves survey generation and import onto public survey hooks and then removes this adapter. |
| `LocalAnalysis` | Bridges a local C1 analysis to the existing `AnalysisType.run` path. The host-owned `target` option selects one comparison. | E2 hosts analyses through the public SDK and removes this adapter. |

Incomplete plugin survey answers are rejected. Desktop drafts may still store an unfinished judgment; synthesis then uses the labeled equal-weight result from the shared calculation checks.

## Verification

```sh
QT_QPA_PLATFORM=offscreen python -m pytest -q tests/test_catalog.py tests/test_plugin_baseline.py tests/test_migrate.py tests/test_analysis.py tests/test_survey.py tests/test_plugin_sdk.py
```

The catalog tests cover two simultaneous releases, pin and digest conflicts, reserved IDs, collisions, unavailable methods, independent alias instances, CLI discovery with and without a path, and plugin survey import. Repeat the A1 numerical, survey and legacy round-trip cases after catalog routing.

C3 loads packages into this catalog. C5 persists locks and official references. Saving a plugin-bearing model remains blocked until that writer exists.
