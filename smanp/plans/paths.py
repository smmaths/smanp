from __future__ import annotations

from pathlib import Path

from smanp.resources import RESOURCES_DIR


def schema_path() -> Path:
    return RESOURCES_DIR / "plans" / "plan.schema.json"


def packaged_design_root() -> Path:
    return RESOURCES_DIR / "design"


def design_corpus_root() -> Path:
    """Resolve editable repo corpus or packaged copy."""
    env = Path(__file__).resolve()
    repo_design = env.parents[2] / "agent-instructions" / "design"
    if (repo_design / "index.yaml").is_file():
        return repo_design
    return packaged_design_root()


def agent_skills_root() -> Path:
    return RESOURCES_DIR / "agent_skills"
