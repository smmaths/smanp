"""A2 experiment. Import only the two trusted source trees beside this script."""

import hashlib
import importlib
import importlib.util
import json
import pickle
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
EMBEDDED = HERE / "embedded" / "awesome"
OFFICIAL = HERE / "distribution" / "awesome"


def package_digest(directory):
    """Include relative names and contents, ignoring interpreter caches."""
    digest = hashlib.sha256()
    for path in sorted(directory.iterdir()):
        if path.is_file():
            for part in (path.name.encode(), path.read_bytes()):
                digest.update(len(part).to_bytes(8, "big"))
                digest.update(part)
    return digest.hexdigest()


def load(directory):
    """Mount a flat fixture package under a name private to its content."""
    name = "_a2_" + package_digest(directory)
    if name in sys.modules:
        return sys.modules[name]
    spec = importlib.util.spec_from_file_location(name, directory / "__init__.py")
    module = importlib.util.module_from_spec(spec)
    # Relative imports and dataclass annotations need this binding during execution.
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def exercise(first):
    original_path = sys.path.copy()
    order = (EMBEDDED, OFFICIAL) if first == "1.4" else (OFFICIAL, EMBEDDED)
    packages = [load(directory) for directory in order]
    assert packages[0] is not packages[1]
    assert packages[0].Awesome.version == first
    assert "PySide6" not in sys.modules
    old = load(EMBEDDED).Awesome()
    new = load(OFFICIAL).Awesome()
    assert old.version == "1.4" and new.version == "2.0"

    case = json.loads((HERE / "migration.json").read_text())
    original = case["original"].copy()
    migrated = new.migrate(original, old.data_version)
    assert original == case["original"]
    assert migrated == case["migrated"]
    for _ in range(3):
        assert old.prioritize(original) == case["linear"]
        assert new.prioritize(migrated) == case["squared"]

    # Pickle only our own objects, while both private modules are still loaded.
    for package in packages:
        scores = package.method.Scores(**package.Awesome.payload(2, 1))
        restored = pickle.loads(pickle.dumps(scores))
        assert type(restored) is type(scores) and restored == scores

    from PySide6 import __version__
    from PySide6.QtWidgets import QApplication

    app = QApplication([])
    events = {"1.4": [], "2.0": []}
    editors = {}
    for package in packages:
        ui = importlib.import_module(".ui", package.__name__)
        assert ui.Awesome is package.Awesome
        version = package.Awesome.version
        editor = ui.AwesomeEditor(events[version].append)
        editors[version] = editor
        editor.show()
    app.processEvents()
    linear, squared = editors["1.4"], editors["2.0"]
    assert linear.isVisible() and squared.isVisible()
    assert type(linear) is not type(squared)
    assert linear.windowTitle() == "Awesome 1.4 — linear"
    assert squared.windowTitle() == "Awesome 2.0 — squared"

    linear.score.setValue(2)
    squared.score.setValue(3)
    assert events == {"1.4": [original], "2.0": [{"values": [3, 1]}]}
    assert new.prioritize(events["2.0"][-1]) == {"A": 0.9, "B": 0.1}
    assert old.prioritize(events["1.4"][-1]) == case["linear"]
    linear.close()
    squared.score.setValue(2)
    app.processEvents()
    assert squared.isVisible()
    assert events["1.4"] == [original]
    assert events["2.0"][-1] == migrated
    assert new.prioritize(events["2.0"][-1]) == case["squared"]
    squared.close()
    assert sys.path == original_path
    assert not any(key == "awesome" or key.startswith("awesome.") for key in sys.modules)
    print(f"PASS {first} first, Python {sys.version.split()[0]}, PySide6 {__version__}")


if __name__ == "__main__":
    if not __debug__ or sys.argv[1:] not in (["1.4"], ["2.0"]):
        sys.exit("Run without optimization: python prototype.py 1.4 or 2.0")
    exercise(sys.argv[1])
