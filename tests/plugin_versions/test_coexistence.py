"""Each import order needs a cold module cache and its own Qt application."""

import os
import subprocess
import sys
from pathlib import Path

import pytest


@pytest.mark.parametrize("first", ["1.4", "2.0"])
def test_awesome_versions(first):
    script = Path(__file__).with_name("prototype.py")
    subprocess.run(
        [sys.executable, "-I", "-B", str(script), first],
        env={
            **os.environ,
            "QT_QPA_PLATFORM": "offscreen",
            "QT_QPA_PLATFORMTHEME": "generic",
            "QT_STYLE_OVERRIDE": "Fusion",
            "XDG_CURRENT_DESKTOP": "generic",
        },
        check=True,
        timeout=30,
    )
