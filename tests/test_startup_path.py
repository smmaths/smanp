"""Launch-argument handling for file association (double-click a .smanp)."""

from smanp.ui.app import startup_model_path


def test_picks_smanp_path() -> None:
    assert startup_model_path([r"C:\Users\me\My Model.smanp"]) == r"C:\Users\me\My Model.smanp"


def test_case_insensitive_extension() -> None:
    assert startup_model_path(["model.SMANP"]) == "model.SMANP"


def test_ignores_options_and_other_files() -> None:
    assert startup_model_path(["--style", "fusion", "notes.txt", "a.smanp", "b.smanp"]) == "a.smanp"


def test_none_when_no_model() -> None:
    assert startup_model_path([]) is None
    assert startup_model_path(["--help", "x.sdmod"]) is None
