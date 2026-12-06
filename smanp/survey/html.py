"""Render a survey spec as one self-contained, offline HTML file."""

from __future__ import annotations

import html
import json
from importlib import resources
from typing import Any


def _template() -> str:
    return (
        resources.files("smanp.resources")
        .joinpath("survey/survey.html")
        .read_text(encoding="utf-8")
    )


def _embed_json(obj: Any) -> str:
    """JSON safe to place inside a ``<script type="application/json">`` element."""
    text = json.dumps(obj, ensure_ascii=False)
    return (
        text.replace("<", "\\u003c")
        .replace(">", "\\u003e")
        .replace("&", "\\u0026")
        .replace("\u2028", "\\u2028")
        .replace("\u2029", "\\u2029")
    )


def render_html(spec: dict[str, Any]) -> str:
    return (
        _template()
        .replace("__TITLE__", html.escape(str(spec.get("title", "Questionnaire"))))
        .replace("__SURVEY_JSON__", _embed_json(spec))
    )
