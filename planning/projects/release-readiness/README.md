# SMAnp release readiness

**Design status — Under review** · **Cross-cutting**

**Tracking** — [#18](https://github.com/smmaths/smanp/issues/18) · [Planning index](../../README.md)

## Problem and scope

The owner separated release verification from [plugin implementation #5](https://github.com/smmaths/smanp/issues/5). Researchers need confidence that an installed build works on their desktop, that they can redistribute examples and that a recipient can reproduce a decision. This project owns the remaining native checks and release decisions. External [readability reviews](../plugin-system/03-delivery.md#manual-readability-review) and the [second researcher trial](../../../tests/fixtures/installed_trial/README.md) follow distribution.

## Related projects and decisions

Follow the [plugin system decisions](../plugin-system/decisions.md) and [optional collection plan](../plugin-collection/README.md). Preserve exact release pins, explicit approval and distribution boundaries. Start with the [technical audit](../plugin-system/acceptance-audit.md) and [installed workflow](../plugin-system/G1-verification.md). Keep new release decisions here and link the affected product documentation.

## Workflow and design

Identify the candidate by commit, SMAnp version and artifact SHA-256. Record the OS, architecture, Python and Qt versions, browser where applicable, expected and observed results, and any assistance needed. Use disposable profiles and synthetic data. Attach evidence to #18. Retest affected paths after fixes and identify the replacement artifact.

## Alternatives and open questions

R2–R5 need documented evidence or an owner decision. No support period, license grant, mathematical equivalence or minimum reader version is assumed. Record the rationale for the chosen policy and any excluded configurations. If a capability cannot be verified, explicitly resolve its release scope before marking the corresponding item complete.

## Delivery and acceptance

The five work packages can proceed independently. R1 and R3 require an installed candidate. Repeat them if the supported matrix changes under R2.

### R1 — Native desktop verification

Install the Windows MSI and macOS DMG in clean profiles. Review existing Linux evidence and complete missing interactive checks. Verify startup, native file pickers and physical drag gestures. Use the installed inverse-cost example with two profiles. Cancel review and confirm the active decision remains unchanged. Retry, verify the digest and approve the reviewed release. Edit the cost and verify the first priority changes from 0.75 to 0.25 and persists after save and reopen. In a separately installed ROC example, drag A above B and C and check weights (11, 5, 2)/18 for A, B, C. Record any native behavior that differs from offscreen automation.

### R2 — SDK support and redistribution

Before publishing API 1, document the compatibility period, supported host, Python, Qt and platform combinations, and archive limits. Compare the stated limits with the implementation and test boundary cases. Review license and attribution terms for templates and each example. Explain what authors may copy, modify and redistribute in the [SDK guide](../../../docs/plugin-sdk.md).

### R3 — Browser verification

Run the [offline surveys](../../../plugins/optional/tests/test_optional_browser.py) against the installed host with an external Chrome or Chromium. Check for unexpected network requests and verify exported answers import correctly. Repeat without a browser and confirm incomplete checks are visible to authors. Document dependencies, commands and the distinction between static validation and a completed browser run.

### R4 — MACBETH validation

Compare the [example](../../../plugins/optional/macbeth/README.md) with an independently derived or published reference. Record citations, category constraints, anchors, objective, optimal-face tie-breaking, normalization and tolerances. Check the worked weights (2/3, 1/3, 0), all-equal judgments and a conflicting case against the [solver criteria](../plugin-system/03-delivery.md#macbeth-solver-requirements). Resolve differences or revise the name and claims before distribution under that name.

### R5 — Reader compatibility

Test a code-only v2 file with a representative older reader in isolation. Record what the reader recognizes, what protections it lacks and the guidance users need. Distinguish that case from a missing official plugin, which must prompt an update without substitution. Decide whether future formats require a minimum reader version and publish the compatibility guidance.
