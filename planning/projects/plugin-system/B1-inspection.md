# B1 — Static package inspection

[Issue #8](https://github.com/smmaths/smanp/issues/8) · [Open protocol](01-resolution.md#open-protocol) · [Execution inventory](A1-baseline.md#execution-inventory)

## Shared entry points

[inspect_package and inspect_artifact](../../../smanp/storage/inspection.py) read inert bytes. No extraction, model construction, migration, plugin imports or evaluation of contributed code occurs during inspection. The existing application still initializes its own built-in registries when importing smanp.

```python
from smanp.storage import inspect_package

snapshot = inspect_package("demo.smanp")
for block in snapshot.code:
    print(block.role, block.location, block.digest)
for plugin in snapshot.plugins:
    print(plugin.lock["id"], plugin.status, plugin.uses)
```

The inventory covers helper code, network and node interpreters, and combiner expressions even when the network or combiner is inactive. Each block digest is SHA-256 over the UTF-8 role, one NUL byte and exact UTF-8 source. A location is empty for decision helpers, a network ID for network code or a network and node ID for node code.

[load_package](../../../smanp/storage/package.py) uses the inspected snapshot before calling Decision.from_dict. It still opens supported legacy files with model code. **Inspection alone does not enforce approval.** B2 and B3 own those checks. Plugin-bearing decisions are refused by the current loader to prevent loss on save. C5 owns actual plugin persistence and the new schema number. Saving validates the temporary archive before replacing the existing file.

## Metadata contract for subsequent work

The [fixtures](../../../tests/test_inspection.py) show the provisional format. Confirm it during C1–C5. No plugin file version has been assigned by this work.

- model.json may include a plugins array. Each lock has id, version, api, digest and data_versions. Qualified references such as acme.awesome:score require a matching lock and a declared prioritizer:score or analysis:score data version. Usage records include comparison keys and network IDs or analysis IDs. Legacy bare IDs stay unchanged.
- Source defaults to independent. An embedded value names an exact plugins/*.smanpplugin member. A declared but absent artifact, altered digest or inconsistent manifest raises InspectionError. Official locks use source = official, may give min_smanp and cannot embed code.
- Supply trusted catalog and installed mappings keyed by (package ID, version) with digest strings. Neither mapping comes from the model. Results distinguish official, installed, embedded, conflict, missing_official and missing_independent. The inspector gives no approvals. B3 should use missing_official for update guidance. B4 can read the manifest, sources and browser_modules from each available artifact.
- manifest.json repeats id, version, api and data_versions and maps each capability in entry_points to a module:class. The digest stays outside the manifest. The canonical digest starts with the bytes of smanp-artifact-v1 and a NUL. In sorted path order, append each UTF-8 path and each uncompressed file body, each prefixed with its own eight-byte unsigned big-endian length. Include all files and exclude directory entries and ZIP metadata. Store as sha256: followed by lowercase hex.

## Limits and follow-up

[Archive validation](../../../smanp/storage/archive.py) supports single-disk standard ZIP directories and stored or deflated files. Provisional limits are 128 MiB per archive, 8 MiB per central directory and per model or manifest, and 4,096 entries and 256 MiB expanded across both layers. The outer plugin member and its expanded contents both count. A decision exceeding these limits may no longer open or save. Revisit thresholds before release, especially for large attachments. Rechecking saves adds one archive read.

Snapshots contain mutable mappings. Keep them private to the host. At the later execution boundary recheck exact bytes and approval, especially if a file or live model changes. File checks cannot establish that code is safe. No plugin discovery, CLI review export, trust storage or runtime isolation is included.

## Resume point

Based on 9d0dc34. Run `python -m pytest -q tests/test_inspection.py` for the 34 focused tests and follow the [A1 environment instructions](A1-baseline.md#reproduce) for the full suite. Static inspection passed for demo.smanp and all 29 example archives. Ruff checks passed on storage and the new tests.

Full regression run with loopback access finished with 347 passed and one existing CV-008 skip. B1 implementation and verification are complete locally. The next assignment is [B2](https://github.com/smmaths/smanp/issues/9).
