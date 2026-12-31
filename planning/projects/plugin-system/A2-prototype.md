# A2 — Two Awesome releases in one process

[Issue #7](https://github.com/smmaths/smanp/issues/7) · [Decisions](decisions.md) · [Assignments](04-issue-breakdown.md#a-baselines-and-feasibility)

**Finding.** Digest-qualified package names worked in both load orders with simultaneous PySide6 editors. Proceed with this approach for the trusted source loader in C3. Keep relative self-imports and package-relative resource lookup in the authoring contract.

## Reproduce from the repository root

```bash
python -m pytest -q -s tests/plugin_versions
```

The [pytest harness](../../../tests/plugin_versions/test_coexistence.py) starts one fresh interpreter per order. Each interpreter loads **both** releases into the same module cache and Qt application. Starting clean prevents earlier imports from masking order-dependent failures.

To check a bundled interpreter without pytest, set PYTHON to its executable path and run the same experiment directly. The generic theme prevents GTK from requesting a display in the Linux package.

```bash
export QT_QPA_PLATFORM=offscreen QT_QPA_PLATFORMTHEME=generic
export QT_STYLE_OVERRIDE=Fusion XDG_CURRENT_DESKTOP=generic
"$PYTHON" -I -B tests/plugin_versions/prototype.py 1.4
"$PYTHON" -I -B tests/plugin_versions/prototype.py 2.0
```

## What the experiment proves

The two directories represent already verified, unpacked source. The [independent 1.4 package](../../../tests/plugin_versions/embedded/awesome/method.py) comes from the model. The [official 2.0 package](../../../tests/plugin_versions/distribution/awesome/method.py) comes from the application. Both have the same Python package, module and class names. Only the source location differs at the loader boundary.

The [test host](../../../tests/plugin_versions/prototype.py) hashes each flat package's sorted filenames and bytes, registers a private package in sys.modules before executing its initializer, then resolves relative imports within that namespace. It never adds a directory to sys.path or registers a bare awesome module. Both versions expose Awesome.payload, prioritize and a lazily loaded AwesomeEditor callback. This is a provisional interface for the experiment. No production SDK is required.

| Check | Expected observation |
|---|---|
| [Migration fixture](../../../tests/plugin_versions/migration.json) | 2.0 converts a copy of the 1.4 fields into an ordered list without altering the original. |
| Alternating calculations | For scores 2 and 1, linear weights are 2/3 and 1/3. Squared weights are 4/5 and 1/5. Qt is absent during these calls. |
| Dataclasses and resources | Each Scores object round-trips to its own class through an in-process pickle. Each editor reads its own title.txt through importlib.resources. |
| Live Qt widgets | Both widgets are visible offscreen. Editing one emits only its own payload shape. After closing the 1.4 window, changing the 2.0 score from 3 to 2 still produces the migrated input and expected result. |

## Limits and handoff

- Use only the checked-in trusted fixtures. Namespacing does not restrict Python permissions, isolate native libraries, prevent process-wide side effects or contain crashes. Never unpickle model data. The pickle check only exercises Python class identity while loaded.
- The test loader assumes immutable flat files and serial imports. C3 needs complete artifact verification, nested paths, failed-import cleanup, concurrency handling and lifetime management. Avoid unloading modules while widgets, signals or instances still reference them. No claim of safe hot unload follows from closing a window.
- Both methods use positive toy inputs. The example demonstrates independent implementation and data versions. It does not establish numerical policy or a stable SDK. C1 defines the public contract.
- B1–B3 own static inspection and approval. C5 owns actual archive storage, distribution lookup and update notices. E4 owns upgrade previews, rollback and the [full Awesome trial](03-delivery.md#awesome-acceptance-trial). No production loader, registry or package format changed.

## Resume point

Application baseline 6878375. Both orders passed on Linux with Python 3.14.6 / PySide6 6.11.0 and Python 3.11.18 / PySide6 6.8.3 extracted from the local smanp_0.1.0_amd64.deb. The second run used the bundled interpreter directly. Installer and other platform checks remain in G1.

Verification complete. The [A1 full-suite command](A1-baseline.md#reproduce) with loopback access passed 313 tests with the existing CV-008 skip. The next independent assignment is [B1](https://github.com/smmaths/smanp/issues/8).
