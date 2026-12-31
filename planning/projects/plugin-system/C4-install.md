# C4 — Installed releases and development snapshots

[Issue #15](https://github.com/smmaths/smanp/issues/15) · [Contracts](02-contracts.md#package-and-host) · [C3 packages](C3-packages.md) · [Approvals](B2-approvals.md)

C4 keeps immutable plugin snapshots on this computer and lets a researcher inspect, install, list, export, disable and remove them. A development folder is not a release. Linking copies a snapshot. Editing the folder does not change that snapshot or a decision already pinned to its digest. Reload is explicit and requires the new digest.

## Store

[`PluginStore`](../../../smanp/plugins/store.py) records independent releases under the same user directory as approvals. Official archives, when present, live in `smanp/resources/plugins` and cannot be installed, disabled or removed by these commands. Their availability changes with SMAnp updates.

Inspection of an archive, project or installed identity reads metadata and the digest. It does not import or run plugin code. Confirmed installation copies the inspected archive and may grant installed trust for that digest. The CLI requires `--digest`. A generic yes is not enough.

Disable hides a release from later resolution. Remove deletes the local snapshot. A decision that still embeds the bytes keeps its copy. Export refuses a release whose manifest sets `redistributable` to false.

## Resolution

Opening and review now pass the host catalog, installed mapping and verified source paths into static inspection. A matching installed or official copy is attached so approval can see the bytes. A different digest stays a conflict. The loader never substitutes another release.

## CLI and Configuration

```sh
smanp plugin list [--model decision.smanp]
smanp plugin inspect <file|folder|id[@version]>
smanp plugin install <file.smanpplugin> --digest sha256:...
smanp plugin export <id[@version]> --out copy.smanpplugin
smanp plugin disable|enable|remove <id[@version]>
smanp plugin link <project> --digest sha256:...
smanp plugin reload <id> --digest sha256:...
smanp plugin unlink <id>
```

`plugin list --model` inspects the saved package. It does not open it. Configuration → Plugins shows installed releases and, when a saved decision is open, that decision’s requirements with use sites, version, digest, source, status and development links.

## Verification

```sh
QT_QPA_PLATFORM=offscreen python -m pytest -q tests/test_plugin_store.py tests/test_plugin_packages.py tests/test_inspection.py tests/test_review.py tests/test_enforcement.py tests/test_ui.py
```

Saving plugin locks is in [C5](C5-locks.md). Upgrade actions remain in E4.
