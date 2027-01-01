# Release verification and resume point

[Parent #5](https://github.com/smmaths/smanp/issues/5) · [Criteria](03-delivery.md) · [Decisions](decisions.md)

Implementation baseline d13ba2f. GitHub remains the work tracker. See the [subsequent technical audit](acceptance-audit.md). External researcher testing follows distribution.

## Reproduce the checks

Use a disposable working directory and a virtual environment. Install the development extras and Playwright. The browser tests look for Google Chrome or Chromium on PATH. Allow local IPC for the regression run. On Linux use the offscreen Qt platform.

```sh
python -m smanp.plugins.official
QT_QPA_PLATFORM=offscreen python -m pytest -q -rs
python -m pip wheel --no-deps --wheel-dir dist .
```

Install the resulting wheel into a separate environment, without an editable checkout. Run `python -I -B tests/installed_plugin_smoke.py` with that interpreter. The script creates two temporary profiles, installs the agent skill for four targets, copies and builds the inverse-cost tutorial, checks the mixed tutorial and official analysis model, verifies refusal before approval and verifies the reopened results. It approves only the tutorial digest in the disposable profile. Repeat with the application directory read-only. The manual [workflow](../../../.github/workflows/plugin-smoke.yml) runs the wheel smoke check on three systems. It restricts write access to the installed package and verifies that a write fails before exercising both profiles. A separate Qt step uses the installed main window, cancels and approves the review dialog for the generated inverse-cost model, changes a cost, refreshes and expands the structure analysis, saves and reopens. The first option must move from 0.75 to 0.25 and stay there after reopening.

Run `python -I -B tests/installed_plugin_smoke.py --qt` on an active desktop or set `QT_QPA_PLATFORM=offscreen` as in CI. The script uses disposable profiles and automatically approves only the generated test release after matching the review details. It drives the editor through its list model. Native installers, file pickers and physical drag gestures still need manual verification.

Verify the six optional packages separately against the installed host using the [collection tests](../../../plugins/optional/tests/). The earlier ROC evidence below describes the pre-split wheel.

## Evidence from this review

Full regression run passed 501 tests. The existing CV-008 full Hamburger import test is explicitly skipped. Its published table oracle passed.

- Linux x86-64, Python 3.14.6. Installed a wheel outside the checkout with system dependencies available to the virtual environment. Made the installed package files and directories read-only. The smoke check passed after correcting inherited permissions on copied examples. Wheel SHA-256 was `087ee4fa3f7809f1b4336d94ad9ccf15b8d882197945e268a387d10099a2b645`. This is a local candidate using the existing package version.
- [Browser checks](../../../plugins/optional/tests/test_optional_browser.py) passed in headless Chrome 159.0.8154.112 with networking disabled. ROC, Simos, MACBETH and AI Markdown produced importable downloads and no external HTTP requests.
- [Release checks](../../../tests/test_plugin_release.py) cover a concurrent writer after preview, interruption at atomic replacement, failed migration, changed ranks without schema change, history, independent copies, Markdown revision guards, settings persistence and use of the two trial plugins together. Interruption is simulated by an exception, not a power-loss test.
- [First-party tests](../../../tests/test_first_party_runtime.py) exercise priority baselines and construct all six analysis options and result views. A legacy model can require the official method during migration before a DecisionAPI exists. Regression tests cover preserving those judgments.
- A fresh agent used the installed CLI, examples and public SDK introspection without repository guidance. It built [squared ratings and local spread](../../../tests/fixtures/installed_trial/README.md), checked both projects and archives and reproduced 0.2 and 0.8 with spread 0.6, ties and invalid ratings. Its findings led to a working starter editor, distinct topic guides, a wired result view and removal of copied caches. Its own method remains calculation-only. The installed wheel also ran the agent's verification script.

## Evidence still needed

1. Verify native macOS and Windows desktop behavior, including startup and review dialogs. Record OS, Python, SMAnp build, digest and test output. The [read-only wheel workflow](https://github.com/smmaths/smanp/actions/runs/53082603517) passed the two-profile checks on all three systems. The installed Qt sequence also passed on a Linux Wayland desktop.
2. After distribution, have independent researchers perform the [manual trace](03-delivery.md#manual-readability-review) on the SDK, first-party sources, ROC, Simos, MACBETH, AI Markdown, Adams AI Discussion and Leave-One-Out. Record where they needed help and repeat after any corrections.
3. After distribution, give a second researcher the trial kit. Record their independent review, approval choices, results and reopened copy. Automated profile isolation cannot establish usability.
4. Before closing, compare the evidence with the full [acceptance trials](03-delivery.md#awesome-acceptance-trial). Offscreen construction and automated browser checks do not certify every interactive desktop path or platform.

Local generated artifacts live under the ignored build/plugin-review directory. The ZIP includes the source projects, cases, plugin archives, digest inventory and a model embedding both releases. The wheel and smoke script are separate. Rebuild trial archives from the fixture directories with `smanp plugin build`. The integration test constructs the sample decision.
