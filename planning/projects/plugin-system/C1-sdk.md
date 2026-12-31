# C1 — Public Python API

[Issue #12](https://github.com/smmaths/smanp/issues/12) · [Contracts](02-contracts.md) · [First-party parity](decisions.md) · [Python guide](../../../docs/plugin-sdk.md) · [Worked example](../../../examples/plugin_sdk/README.md)

## Implementation

- [Public calculation contracts](../../../smanp/plugin/__init__.py) and [testing helpers](../../../smanp/plugin/testing.py) import independently of Qt. Accessing DecisionAPI from the root package loads the existing library on demand. Only the [desktop interface](../../../smanp/plugin/ui.py) needs PySide6.
- The [host checks](../../../smanp/plugin/_host.py) apply typed defaults, validate by stable ID, normalize weights centrally, distinguish incomplete judgments from failures and return detached finite JSON analysis results. The examples use only public imports. Origin and approval are concerns of the resolver and loader.
- The first implementation supports numeric per-option inputs, custom parsers, frozen scalar settings and options, and local analysis of a comparison. The inverse-cost and shortlist examples demonstrate the calculation contract. They are separate from the planned end-to-end examples and first-party migrations.

## Verification and resume point

Base revision `8433e02`. Local C1 implementation and tests complete. The [41 SDK cases](../../../tests/test_plugin_sdk.py) passed in a full offscreen run with 407 passed and one existing CV-008 skip. The worked README snippet ran with `python -S`. A temporary wheel installation included the SDK type marker and Qt module and reproduced both calculations without site packages.

```sh
QT_QPA_PLATFORM=offscreen python -m pytest -q tests/test_plugin_sdk.py
ruff check smanp/__init__.py smanp/plugin examples/plugin_sdk tests/test_plugin_sdk.py
mypy --ignore-missing-imports --follow-imports=skip smanp/plugin examples/plugin_sdk
```

Ruff and the scoped mypy check passed. The latter skips external imports, including missing PySide6 typing metadata.

[Issue #13](https://github.com/smmaths/smanp/issues/13) owns per-decision resolution and compatibility with the [A1 baseline](A1-baseline.md). Pass qualified capability IDs and judgment locations into the shared checks. Enforce [B3](B3-enforcement.md) before executing model-supplied code. [Issue #14](https://github.com/smmaths/smanp/issues/14) owns package building and loading. Later phases extend host services for synthesis, scenarios and desktop integration.
