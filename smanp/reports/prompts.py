from __future__ import annotations

from typing import TYPE_CHECKING

from smanp.reports.cli_path import resolve_smanp_cli
from smanp.reports.status import reason_line, report_status

if TYPE_CHECKING:
    from smanp.model.decision import Decision, Report


def _q(s: str) -> str:
    return '"' + str(s).replace('"', '\\"') + '"'


def _cli() -> str:
    """Quoted CLI invocation for shell-safe paste into agent prompts."""
    raw = resolve_smanp_cli()
    # Module form: ``/path/python -m smanp.cli.main`` — quote only the executable.
    if " -m " in raw:
        exe, _, rest = raw.partition(" -m ")
        return f"{_q(exe)} -m {rest}"
    return _q(raw)


def _plugin_note(decision: Decision) -> str:
    locks = []
    snapshot = getattr(decision, "package_snapshot", None)
    if snapshot is not None:
        locks = [item.lock for item in snapshot.plugins]
    if not locks:
        return ""
    lines = ["Plugin releases locked in this decision:"]
    for lock in locks:
        lines.append(
            f"- {lock.get('id')} {lock.get('version')} {lock.get('digest')} ({lock.get('source', 'independent')})"
        )
    lines.append("Unavailable plugins and stale AI Markdown scores must be reported, not silently replaced.")
    return "\n".join(lines) + "\n\n"


def _saved_priority_note(decision: Decision) -> str:
    rows = getattr(decision, "saved_priorities", None) or {}
    if not rows:
        return ""
    lines = [
        "Saved priorities are stored for these comparisons. Reuse them only with "
        "--use-saved-priorities, and only when a matching plugin cannot run:"
    ]
    for row in rows.values():
        lines.append(
            f"- {row.get('network')} {row.get('comparison')} {row.get('view_point')} "
            f"{row.get('capability')} {row.get('digest')}"
        )
    return "\n".join(lines) + "\n\n"


def report_prompt(decision: Decision, report: Report, package_path: str) -> str:
    st = report_status(decision, report)
    pkg = _q(package_path)
    rname = _q(report.name)
    cli = _cli()
    if st.kind == "none":
        return (
            f"Generate the report {rname} in {pkg}.\n\n"
            f"This report has no generated files yet.\n"
            f"Instructions changed: {report.instructions_changed_at}\n\n"
            f"Use this Saint Martin ANP CLI (full path from the running app):\n"
            f"{cli}\n\n"
            f"Read the instructions:\n"
            f"{cli} report-instructions {pkg} --report {rname}\n\n"
            f"Follow those instructions. Attach each finished file under a stable name:\n"
            f"{cli} add-report-attachment {pkg} --report {rname} --name \"<name>\" --file \"<path>\"\n\n"
            f"{_plugin_note(decision)}{_saved_priority_note(decision)}".rstrip()
        )
    attach_lines = "\n".join(
        f"{cli} add-report-attachment {pkg} --report {rname} --name {_q(f.name)} --file \"<path>\""
        for f in report.files
    )
    current = "\n".join(
        f"- {f.name}   generated {f.generated_at}" for f in report.files
    )
    return (
        f"Regenerate the report {rname} in {pkg}.\n\n"
        f"{reason_line(st.kind)}\n"
        f"Model changed: {decision.model_changed_at}\n"
        f"Instructions changed: {report.instructions_changed_at}\n\n"
        f"Use this Saint Martin ANP CLI (full path from the running app):\n"
        f"{cli}\n\n"
        f"Read the instructions:\n"
        f"{cli} report-instructions {pkg} --report {rname}\n\n"
        f"Follow those instructions. Attach each finished file under the same name "
        f"so it replaces the current file:\n"
        f"{attach_lines}\n\n"
        f"Current files:\n{current}\n\n"
        f"{_plugin_note(decision)}{_saved_priority_note(decision)}".rstrip()
    )


def stage_update_prompt(decision: Decision, package_path: str) -> str:
    pkg = _q(package_path)
    cli = _cli()
    groups: dict[str, list[Report]] = {
        "model": [],
        "instr": [],
        "both": [],
        "none": [],
        "current": [],
    }
    for report in decision.reports:
        st = report_status(decision, report)
        groups[st.kind].append(report)

    def names(items: list[Report]) -> str:
        if not items:
            return "(none)"
        return ", ".join(_q(r.name) for r in items)

    if (
        not groups["model"]
        and not groups["instr"]
        and not groups["both"]
        and not groups["none"]
    ):
        return (
            f"Update the reports in {pkg} that are out of date or not yet generated. "
            f"Leave the current reports as they are.\n\n"
            f"Model changed: {decision.model_changed_at}\n\n"
            f"Every report is current. There is nothing to generate."
        )

    sections = [
        f'Out of date, because the model changed: {names(groups["model"])}',
        f'Out of date, because the instructions changed: {names(groups["instr"])}',
        f'Out of date, because the model changed and its instructions changed: {names(groups["both"])}',
        f'Not yet generated: {names(groups["none"])}',
        f'Current, leave as they are: {names(groups["current"])}',
    ]
    return (
        f"Update the reports in {pkg} that are out of date or not yet generated. "
        f"Leave the current reports as they are.\n\n"
        f"Model changed: {decision.model_changed_at}\n\n"
        + "\n".join(sections)
        + "\n\n"
        f"Use this Saint Martin ANP CLI (full path from the running app):\n"
        f"{cli}\n\n"
        f"For each report below, read its instructions:\n"
        f"{cli} report-instructions {pkg} --report \"<report>\"\n\n"
        f"Follow those instructions. When a report already lists files, attach each "
        f"finished file under the same name so it replaces the current file. When a "
        f"report has no files, choose a stable name for each finished file.\n"
        f"{cli} add-report-attachment {pkg} --report \"<report>\" --name \"<name>\" --file \"<path>\""
    )
