"""Build distribution assets explicitly. Runtime discovery only reads them."""
from pathlib import Path

from smanp.plugins.build import build_plugin
from smanp.resources import RESOURCES_DIR


def official_archive_dir() -> Path:
    return RESOURCES_DIR / "plugins"


def ensure_official_archives() -> Path:
    """Locate the shipped artifacts without trusting adjacent source directories."""
    return official_archive_dir()


def build_distribution(root: Path) -> None:
    for name in ("methods", "analyses"):
        build_plugin(root / "official" / name, official_archive_dir() / f"smmaths-{name}.smanpplugin")


if __name__ == "__main__":
    build_distribution(Path.cwd())
