# C6 — Unavailable data and saved priorities

[Issue #17](https://github.com/smmaths/smanp/issues/17) · [Storage](01-resolution.md#storage-and-reproduction) · [C5 locks](C5-locks.md)

C6 keeps opaque judgments, unavailable analyses and matching saved local priorities when a plugin cannot run. Saved rows never replace approval, a missing official release or the implementation itself.

## Rows

[`plugins/saved-priorities.json`](../../../smanp/storage/priorities.py) stores normalized vectors by network, comparison and view point. Each row fingerprints the capability, digest, data version, payload and ordered calculation context, including names, settings, scales, inversion and resolution. Canonical JSON keeps the fingerprint stable.

Save As writes the current matching rows and the original payloads. A later edit that changes those inputs drops the stale row.

## Reuse

Synthesis and local priority use a saved row only after explicit opt-in (`--use-saved-priorities`). The host checks option IDs, shape, finite nonnegative values and normalization. Results, CLI output and report prompts identify reused rows. Analyses still require a live calculation and do not read saved priorities.

## Verification

```sh
QT_QPA_PLATFORM=offscreen python -m pytest -q tests/test_saved_priorities.py tests/test_plugin_locks.py tests/test_plugin_store.py
```
