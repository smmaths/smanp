# C5 — Exact plugin locks

[Issue #16](https://github.com/smmaths/smanp/issues/16) · [Storage](01-resolution.md#storage-and-reproduction) · [C4 install](C4-install.md) · [Official releases](01-resolution.md#official-releases)

C5 writes schema 4 whenever a decision names a plugin capability. Legacy models without locks still write schema 2 or 3. Readers that predate schema 4 refuse the file and ask for an update.

## Locks

[`build_locks`](../../../smanp/storage/locks.py) scans every network, including inactive ones, and every analysis. One package keeps one exact release. A previously embedded independent release stays embedded after a later official promotion. Redistributable independent bytes are copied into `plugins/`. Nonredistributable independent releases keep acquisition metadata only. Official locks store the reference, digest, API, data versions and runtime provenance. They never embed executable resources.

Save writes a temporary archive, inspects it, then replaces the original. A failed write leaves the previous bytes unchanged.

## Opening

Inspection still verifies embedded bytes even when an installed copy exists. A conflicting installed digest does not substitute. A missing official release keeps the decision closed. Desktop and CLI report `smanp_update_required` and tell the user to update SMAnp.

After approval, trusted `cases.json` known-answer checks run once per digest and runtime. Drift is recorded on the decision. Historical results are not rewritten.

## Verification

```sh
QT_QPA_PLATFORM=offscreen python -m pytest -q tests/test_plugin_locks.py tests/test_plugin_store.py tests/test_plugin_packages.py tests/test_inspection.py tests/test_conversion.py
```

Saved priorities are in [C6](C6-priorities.md).
