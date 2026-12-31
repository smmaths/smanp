"""Load both Awesome releases through the production loader."""

import importlib
import pickle
import sys
from pathlib import Path

from smanp.plugin import calculate
from smanp.plugin.testing import assert_priorities, comparison
from smanp.plugins.loader import load_artifact, namespace_for
from smanp.storage.inspection import inspect_artifact


def exercise(first: str, archives: dict[str, Path]) -> None:
    original_path = sys.path.copy()
    order = ("1.4", "2.0") if first == "1.4" else ("2.0", "1.4")
    loaded = []
    for version in order:
        artifact = inspect_artifact(archives[version])
        namespace = load_artifact(artifact)
        loaded.append((version, namespace))
        assert namespace == namespace_for(artifact.digest)
        assert "awesome" not in sys.modules
    assert sys.path == original_path
    packages = {
        version: importlib.import_module(f"{namespace}.awesome")
        for version, namespace in loaded
    }
    for version, namespace in loaded:
        assert f"{namespace}.awesome.ui" not in sys.modules
    pair = comparison({"a": "A", "b": "B"})
    payload = {"a": 2, "b": 1}
    expected = {
        "1.4": {"a": 2 / 3, "b": 1 / 3},
        "2.0": {"a": 4 / 5, "b": 1 / 5},
    }
    for version, module in packages.items():
        result = calculate(module.Awesome(), payload, pair)
        assert_priorities(result, expected[version])
        method = importlib.import_module(f"{packages[version].__name__}.method")
        scores = method.Scores(payload)
        restored = pickle.loads(pickle.dumps(scores))
        assert type(restored) is type(scores) and restored == scores

    from PySide6.QtWidgets import QApplication

    from smanp.plugin import PriorityContext
    from smanp.plugin.ui import EditorActions

    app = QApplication.instance() or QApplication([])
    ctx = PriorityContext(
        network_id=pair.network_id,
        key=pair.key,
        view_point_id=pair.view_point_id,
        options=pair.options,
        settings=None,
    )
    editors = {}
    for version, namespace in loaded:
        ui = importlib.import_module(f"{namespace}.awesome.ui")
        actions = EditorActions(
            commit=lambda payload: True,
            commit_settings=lambda settings: True,
            preview=lambda payload, version=version: calculate(
                packages[version].Awesome(), payload, pair
            ),
            set_draft=lambda draft: None,
            clear=lambda: None,
        )
        editor = ui.AwesomeEditor(ctx, actions)
        editor.display({"a": 2, "b": 1})
        editor.show()
        editors[version] = editor
    app.processEvents()
    assert editors["1.4"].windowTitle() == "Awesome 1.4 — linear"
    assert editors["2.0"].windowTitle() == "Awesome 2.0 — squared"
    editors["1.4"].close()
    editors["2.0"].fields["a"].setValue(3)
    app.processEvents()
    result = calculate(packages["2.0"].Awesome(), {"a": 3, "b": 1}, pair)
    assert_priorities(result, {"a": 9 / 10, "b": 1 / 10})
    editors["2.0"].close()


if __name__ == "__main__":
    exercise(sys.argv[1], {"1.4": Path(sys.argv[2]), "2.0": Path(sys.argv[3])})
