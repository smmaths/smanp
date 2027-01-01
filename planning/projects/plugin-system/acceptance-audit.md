# Issue #5 acceptance audit

[Acceptance criteria](03-delivery.md) · [Issue](https://github.com/smmaths/smanp/issues/5) · [Installed checks](G1-verification.md)

Starting point cf8f00d. The owner deferred independent researcher reviews and the second researcher trial until after distribution. These remain follow-ups. The native desktop checks and release policy decisions are separate from these two technical audits.

## Resume checklist

- [x] Exercise first-party editor and survey parity, headless results, locks and missing-release handling.
- [x] Verify Awesome coexistence, upgrades, saved priorities and report freshness.
- [x] Check optional examples and live agent operations.
- [x] Run regression tests and reconcile evidence with #5.

## First pass

45 tests passed across test_first_party_runtime, test_plugin_release, test_reports and test_enforcement after two fixes. Host discovery previously retained stale package paths and digests between opens. Refresh discovered sources on each attachment, retaining explicit host inputs. Report generation and upgrades shared second-resolution timestamps. Preserve fractional timestamps and parse legacy UTC values before comparison.

All six Data editors load through the SDK. The desktop and CLI reject both missing first-party packages with their IDs and versions, retain the active model and reopen with the exact distribution. Two Awesome windows and CLI calls agree on 0.7 versus 0.4 for the same option. Refusal preserves the upgraded window. A new comparison still uses 1.4 after approval. An upgraded copy invalidates the original report without changing the source.

## Example audit and resume instructions

- The six first-party survey-to-synthesis baselines are in tests/test_plugin_baseline.py. tests/test_first_party_runtime.py rebuilds both official packages and compares shipped digests. tests/test_analysis.py runs the six calculations. tests/test_plugin_locks.py and tests/test_plugin_examples.py cover saving official references, Save As, inactive networks and promotion. tests/test_approvals.py and tests/test_inspection.py reject spoofed identities.
- tests/test_plugin_release.py now verifies explicit matching saved-priority reuse for missing Awesome 1.4 even when 2.0 is available. Existing tests cover changed schema, unchanged schema, cancel by discarding preview, failed conversion, concurrent edits, interrupted replacement and history.
- Simos 1.0.1 fixes cross-viewpoint ratio leakage, all-tied sweeps and missing intermediate ranks. Data versions stay at 1. Catalog digest rebuilt. The Qt test requires a fresh gap and retains unaffected gaps. The ratio fixture checks all five values against the exact winner and scores.
- Complete conflicting MACBETH judgments now survive CLI save and reopen for consistency analysis. Invalid structure is still rejected. Tests exercise equalities, inconsistent baselines, contiguous shifts and infeasible perturbations. Independent naming and attribution review remains a release decision.
- The collection tests verify both Leave-One-Out views and the exact Ann fixture, multi-network Markdown scopes, live agent updates, offline surveys and the original Adams 0.1.0 trial in the presence of 0.2.0. Current manual exchange checks live in plugins/optional/adams-discussion/verify.py.
- The read-only Linux wheel and Qt smoke passed. Initial installed suite found two checkout-relative example paths. Both tests now use RESOURCES_DIR. The acceptance workflow runs tests outside the checkout and release publication requires that workflow.

## Verified results and handoff

Linux x86-64, Python 3.14.6, offscreen Qt. The full regression run passed 536 tests and skipped the existing slow CV-008 calculation. The read-only installation passed CLI and Qt smoke tests. Wheel SHA-256 was `2e70a2de985c097cb3dca7b064a3c317b737ac7509648c08c923d7600bfd2408`.

The installed workflow commands passed 130 host tests, 39 optional tests including offline Chrome and the Adams manual exchange verification script. The ROC test was subsequently expanded to cover partial input, duplicates, a Qt row move, CLI editing and second-profile synthesis. It passed separately in both the checkout and installed wheel.

Reproduce with the [G1 commands](G1-verification.md) and the final two steps in the [acceptance workflow](../../../.github/workflows/optional-plugins.yml) using an installed wheel and a fresh RUNNER_TEMP. The tests use disposable profiles. Keep private data out of fixtures.

At e8f0970, [installed acceptance](https://github.com/smmaths/smanp/actions/runs/53151881791), [three-platform wheel and Qt tests](https://github.com/smmaths/smanp/actions/runs/53151874499) and [release packaging](https://github.com/smmaths/smanp/actions/runs/53151876681) passed. The main-branch run did not publish a release. Native desktop verification and policy decisions moved to [release readiness](../release-readiness/README.md) in [#18](https://github.com/smmaths/smanp/issues/18). External readability and second-researcher trials follow distribution.
