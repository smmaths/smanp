"""Reject host distributions containing optional projects or their archives."""

import json
from pathlib import Path
import sys
import tarfile
import zipfile


def members(path):
    if path.suffix == ".whl":
        with zipfile.ZipFile(path) as archive:
            return archive.namelist()
    with tarfile.open(path) as archive:
        return archive.getnames()


def check(path):
    root = Path(__file__).resolve().parents[1] / "plugins" / "optional"
    rows = json.loads((root / "catalog.json").read_text(encoding="utf-8"))["plugins"]
    directories = {"plugins/optional"}
    for row in rows:
        directories.add(row["path"])
        source = root / row["path"] / "src"
        directories.update(p.parent.name for p in source.glob("*/__init__.py"))

    for name in members(path):
        leaked = any(f"/{folder}/" in f"/{name}/" for folder in directories)
        if name.endswith(".smanpplugin"):
            leaked |= any(Path(name).name.startswith(row["id"] + "-") for row in rows)
        if leaked:
            raise SystemExit(f"{path} contains optional plugin material in {name}")


if __name__ == "__main__":
    for argument in sys.argv[1:]:
        check(Path(argument))
