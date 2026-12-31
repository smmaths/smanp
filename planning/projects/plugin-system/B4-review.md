# B4 — Static review export

[Issue #11](https://github.com/smmaths/smanp/issues/11) builds on [inspection](B1-inspection.md), [decision-scoped approvals](B2-approvals.md) and [approval enforcement](B3-enforcement.md) at `869c18b`. See the [desktop and CLI workflow](../../../docs/plugin-review.md).

## Implementation

- [The exporter](../../../smanp/storage/review.py) reads the inspected package without constructing a decision. The review prompt and inventory cover all supplied sources, including previously approved content. Fresh directories and neutral filenames prevent overwriting an earlier review or installing contributor instructions in the review workspace.
- [The desktop](../../../smanp/ui/approval.py) offers export before opening and from the approval prompt. The latter compares the current package to the opening snapshot. Export leaves the decision closed. Copying the prompt is optional.
- [The CLI](../../../smanp/cli/main.py) separates review from trust. A grant requires an exact digest found by inspecting the original package again. The exported inventory is never authoritative. Agent instructions require explicit direction after review.
- The host may supply distribution archive paths keyed by package ID and version alongside the trusted catalog. Only matching source bytes are included. Default distribution mappings remain empty pending first-party packaging. Model labels cannot supply either mapping.

## Verification

Run `QT_QPA_PLATFORM=offscreen python -m pytest -q tests/test_review.py`. The [tests](../../../tests/test_review.py) check marker code, private data warnings, exact source and digest round trips, neutralized filenames, cancellation, replacement during review, explicit grants, scope and unavailable distribution source.

**Resume point.** Local implementation verified against base `869c18b`. The full offscreen suite with loopback passed 366 tests including all six new review cases. The existing slow CV-008 case was skipped. Ruff checks on the changed Python files and Git whitespace checks passed.
