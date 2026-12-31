# B3 — Approval enforcement

[Issue #10](https://github.com/smmaths/smanp/issues/10) builds on [static inspection](B1-inspection.md) and [per-user approvals](B2-approvals.md) at `01100ec`. See the [open protocol](01-resolution.md) and [user guide](../../../docs/new_anp_structures.md#reviewing-decision-code).

## Where enforcement happens

1. [Package loading](../../../smanp/storage/package.py) inspects the archive before model construction and legacy migration. Direct dictionary construction cannot supply an archive or a verified decision path. Use package loading for models with plugins or code.
2. [The shared check](../../../smanp/storage/gate.py) first compares all official locks with the host catalog. A missing or mismatched release blocks opening even with saved priorities or prior manual approval. The default catalog is empty until the distribution supplies releases.
3. Every present embedded artifact and model source needs approval, including inactive code. The desktop shows pending items together. Review alone grants nothing. If the archive changes during the prompt, opening fails before granting approval. The constructor consumes the inspected snapshot.
4. [DecisionAPI](../../../smanp/library.py) checks current sources before synthesis, previews, analysis, local priorities, survey work, conversion and saving. IPC checks the live window before dispatch. Proposed edits are checked before assignment. Unsaved approvals last for that model session. A new path needs its own approval.
5. Availability is separate. An approved artifact may still have no runtime implementation. The desktop identifies unavailable analysis and prioritizer types. The loader retains the inspected package and refuses to write plugin-bearing models to avoid losing data.

## Verification and handoff

Run the [boundary tests](../../../tests/test_enforcement.py) and [approval tests](../../../tests/test_approvals.py) with loopback available for IPC.

```sh
QT_QPA_PLATFORM=offscreen QT_QPA_PLATFORMTHEME=generic XDG_CURRENT_DESKTOP=generic QT_STYLE_OVERRIDE=Fusion python -m pytest -q tests/test_enforcement.py tests/test_approvals.py
```

The fixtures generate temporary legacy packages with marker code, an embedded analysis, and official locks with saved priorities. They exercise cancellation, mixed grants, changes during and after review, desktop startup, IPC, import, refresh, CLI output, unavailable analysis and matching distribution metadata.

B4 owns AI review export and explicit trust commands. Runtime loading and distribution discovery are separate follow-up work. C5 owns the new schema and lossless writing. Approval does not isolate Python or interrupt a calculation already running.

**Resume point.** Local implementation verified against base `01100ec`. The full offscreen suite with loopback passed 360 tests and skipped the existing slow CV-008 case. All six new boundary tests passed.
