"""Installable agent skills catalog (Cursor, Claude, ChatGPT, generic)."""

from smanp.agent_skills.catalog import (
    get_skill,
    install_skill,
    list_skills,
    show_skill,
    uninstall_skill,
)

__all__ = [
    "get_skill",
    "install_skill",
    "list_skills",
    "show_skill",
    "uninstall_skill",
]
