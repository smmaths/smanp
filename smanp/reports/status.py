from __future__ import annotations

from dataclasses import dataclass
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
    model_stale = any(f.generated_at < decision.model_changed_at for f in report.files)
    instr_stale = any(
        f.generated_at < report.instructions_changed_at for f in report.files
    )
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
