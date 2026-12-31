# C3 — Plugin packages and loading

[Issue #14](https://github.com/smmaths/smanp/issues/14) · [Contracts](02-contracts.md#package-and-host) · [A2 prototype](A2-prototype.md) · [C2 catalogs](C2-catalog.md) · [B3 enforcement](B3-enforcement.md)

C3 builds a `.smanpplugin` archive from a `src` layout project and loads those exact bytes after approval. Installation, the plugin manager and decision persistence remain in C4 and C5.

## Build

[`build_plugin`](../../../smanp/plugins/build.py) reads `pyproject.toml` and `src/`. It writes a generated `manifest.json` from `tool.smanp.id`, `project.version`, `tool.smanp.api` and the `smanp.prioritizers` / `smanp.analyses` entry points. The archive also keeps license, README, `docs/`, cases, resources and browser modules. ZIP timestamps and order are fixed. The [canonical digest](B1-inspection.md) ignores ZIP metadata and changes when any file byte changes.

The builder inspects the archive before returning it. It does not import the project.

## Load

[`loader.py`](../../../smanp/plugins/loader.py) extracts verified files to a digest-private directory and imports them as `_smanp_<digest>`. The original package name is never registered, and `sys.path` is unchanged. Relative imports, dataclasses and `importlib.resources` resolve inside that namespace.

[Package loading](../../../smanp/storage/package.py) still inspects and enforces approval first. It then binds each available artifact whose digest matches the lock. A missing, conflicting or failed release stays pinned and unbound. Lookups do not fall through to another copy. A failed import removes that digest's modules. Loaded modules stay in memory while editors may still reference them.

Official or installed copies load only when the host supplies matching distribution bytes. [C4](C4-install.md) owns the installed store.

## Verification

```sh
QT_QPA_PLATFORM=offscreen python -m pytest -q tests/test_plugin_packages.py tests/plugin_versions/test_coexistence.py tests/test_inspection.py tests/test_review.py tests/test_enforcement.py
```

The package tests rebuild the same archive twice, recompute the digest after a ZIP metadata change, round-trip review bytes, refuse unapproved import, load two Awesome releases in one process, and cover both trial orders, failed-import cleanup, revocation and changed bytes.

CLI authoring commands remain in D3. Installation is in [C4](C4-install.md). Saving a plugin-bearing decision remains blocked until C5.
