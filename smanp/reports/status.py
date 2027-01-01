from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from smanp.model.decision import Decision, Report


@dataclass(frozen=True)
class ReportStatus:
    kind: str  # none | model | instr | both | current
    label: str
    chip: str  # "" | warn | ok


def report_status(decision: Decision, report: Report) -> ReportStatus:
    if not report.files:
        return ReportStatus(kind="none", label="Not generated", chip="")
    # Legacy timestamps omit fractions. String order puts "00Z" after "00.123Z".
    try:
        oldest = min(datetime.fromisoformat(f.generated_at) for f in report.files)
        model_stale = oldest < datetime.fromisoformat(decision.model_changed_at)
        instr_stale = oldest < datetime.fromisoformat(report.instructions_changed_at)
    except (ValueError, TypeError):
        return ReportStatus(kind="both", label="Out of date · invalid timestamp", chip="warn")
    if model_stale and instr_stale:
        return ReportStatus(
            kind="both",
            label="Out of date · model and instructions",
            chip="warn",
        )
    if model_stale:
        return ReportStatus(
            kind="model",
            label="Out of date · model changed",
            chip="warn",
        )
    if instr_stale:
        return ReportStatus(
            kind="instr",
            label="Out of date · instructions changed",
            chip="warn",
        )
    return ReportStatus(kind="current", label="Current", chip="ok")


def reason_line(kind: str) -> str:
    if kind == "model":
        return (
            "This report is out of date because the model changed after its "
            "files were generated."
        )
    if kind == "instr":
        return (
            "This report is out of date because its instructions changed after "
            "its files were generated."
        )
    if kind == "both":
        return (
            "This report is out of date because the model changed and its "
            "instructions changed after its files were generated."
        )
    return ""
