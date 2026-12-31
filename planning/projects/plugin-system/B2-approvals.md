# B2 — Per-user code approvals

[Issue #9](https://github.com/smmaths/smanp/issues/9) · [Inspection contract](B1-inspection.md) · [Open protocol](01-resolution.md#open-protocol)

## Calling the store

The CLI and desktop both use [DecisionAPI.approvals](../../../smanp/library.py). The [ApprovalStore](../../../smanp/storage/approvals.py) receives inspected CodeBlock or Artifact objects. A lock entry, claimed publisher or reported availability alone cannot authorize execution.

1. Inspect the decision and any available artifacts without executing them. Use status(item, decision=path) to distinguish unapproved, decision, installed, official and revoked.
2. After explicit confirmation call approve(item, digest=reviewed_digest, decision=path). Only confirmed installation can call approve_installed(artifact, digest=reviewed_digest). Model Python is never eligible for installed trust.
3. Call require(item, decision=path) at the operation boundary. This recomputes the digest and reads committed rules afresh. Changed bytes or metadata fail verification. Unapproved or revoked items raise PermissionError. Treat database failures as errors and stop.
4. Use revoke(digest, decision=path) for a local denial. Use revoke(digest) to clear all grants for that digest and deny it across decisions, including official releases. A later explicit scoped grant can restore access for that path alone.

## Identity and precedence

- Canonical absolute paths distinguish decision approvals. Moving a file or saving a copy does not transfer those grants. The same source at the same path and in the same role retains its identity. Exact source text and role determine the digest, including whitespace.
- A decision rule takes precedence over user-wide grants. Without a local rule, a global denial precedes the host catalog and installed trust. Only an exact package ID, release and verified digest in the host-supplied catalog establishes official status. An independently released predecessor has a separate digest.
- SQLite stores only digest, scope and allow/deny under smanp/approvals.sqlite3 in the user's configuration directory. The base is XDG_CONFIG_HOME or ~/.config on Linux, Library/Application Support under the home directory on macOS, and LOCALAPPDATA on Windows. Qt application names and model contents do not select the store. Opening a new store for status checks alone creates no files.

## Handoff to B3

B2 checks explicit revocations before synthesis and preview, including sessions opened before another process revoked access. The cache key includes live code identities. A failed open leaves the previous decision and path paired.

**Full approval enforcement remains in [#10](https://github.com/smmaths/smanp/issues/10).** Legacy code without a stored decision still follows existing execution behavior until B3. Use the strict require check for all executable items before model construction and again before use, including IPC, live edits and reloads. Keep availability and trust separate. Official catalogs come from the distribution. The current default catalog is empty. B4 owns user-facing review and trust commands. Approval does not sandbox Python or interrupt an operation already running.

## Verification and resume point

Base revision 964e50e. Implementation and local verification complete. Run the [approval tests](../../../tests/test_approvals.py) with:

```bash
QT_QPA_PLATFORM=offscreen QT_QPA_PLATFORMTHEME=generic XDG_CURRENT_DESKTOP=generic QT_STYLE_OVERRIDE=Fusion python -m pytest -q tests/test_approvals.py
```

Seven focused tests passed, including a separate CLI process revoking a live desktop session and a marker proving the next synthesis did not execute the interpreter. The [full suite](A1-baseline.md#reproduce) with the same Qt settings and local socket access passed 354 tests with the existing CV-008 skip. The extracted Linux 0.1.0 interpreter also passed a store smoke test with the checkout and pyanp 0.5.0 supplied separately. Its original pyanp 0.3.1 lacks incon_gci, so that run does not validate the unchanged installer.
