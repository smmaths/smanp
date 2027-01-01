from __future__ import annotations

from pathlib import Path

from smanp.cli.main import main
from smanp.library import DecisionAPI
from smanp.model.decision import Decision, Report, ReportFile, utc_now_iso
from smanp.reports.prompts import report_prompt, stage_update_prompt
from smanp.reports.status import report_status
from smanp.reports.templates import list_templates, save_user_template, search_templates


def test_report_model_round_trip(tmp_path: Path) -> None:
    api = DecisionAPI()
    api.new("Fleet")
    model_clock = api.decision.model_changed_at
    assert model_clock
    item = api.add_report("Brief", instructions="# Brief\n\nDo the thing.\n")
    assert item.instructions_changed_at
    # Create does not move model clock.
    assert api.decision.model_changed_at == model_clock
    path = tmp_path / "fleet.smanp"
    api.save(path)

    api2 = DecisionAPI()
    api2.open(path)
    assert api2.decision.model_changed_at == model_clock
    assert len(api2.list_reports()) == 1
    r = api2.list_reports()[0]
    assert r.name == "Brief"
    assert r.instructions.startswith("# Brief")
    assert r.instructions_changed_at == item.instructions_changed_at


def test_status_and_prompts() -> None:
    d = Decision.new("Car")
    d.model_changed_at = "2026-12-02T14:10:00Z"
    report = Report(
        id="rep_1",
        name="Benefits brief",
        instructions="# Benefits\n",
        instructions_changed_at="2026-12-01T13:02:00Z",
        files=[],
    )
    d.reports.append(report)
    assert report_status(d, report).kind == "none"
    gen = report_prompt(d, report, "/tmp/car.smanp")
    assert "Generate the report" in gen
    assert "no generated files yet" in gen
    assert 'report-instructions "/tmp/car.smanp"' in gen
    assert "Use this Saint Martin ANP CLI" in gen

    report.files = [
        ReportFile(
            name="Benefits brief.html",
            attachment_id="att_1",
            generated_at="2026-12-01T18:00:00Z",
        )
    ]
    assert report_status(d, report).kind == "model"
    regen = report_prompt(d, report, "/tmp/car.smanp")
    assert "Regenerate the report" in regen
    assert "model changed after its files" in regen

    report.instructions_changed_at = "2026-12-02T18:00:00Z"
    report.files[0].generated_at = "2026-12-02T16:00:00Z"
    # generated after model, before instructions
    assert report_status(d, report).kind == "instr"

    report.files[0].generated_at = "2026-12-01T12:00:00Z"
    assert report_status(d, report).kind == "both"

    report.files[0].generated_at = "2026-12-02T19:00:00Z"
    assert report_status(d, report).kind == "current"
    stage = stage_update_prompt(d, "/tmp/car.smanp")
    assert "Every report is current" in stage or "leave as they are" in stage


def test_add_report_attachment_replace_no_model_clock(tmp_path: Path) -> None:
    api = DecisionAPI()
    api.new("X")
    clock = api.decision.model_changed_at
    report = api.add_report("Note", instructions="# Note\n")
    api.set_report_instructions(report.id, "# Note\n\nUpdated.\n")
    instr_clock = api.decision.report(report.id).instructions_changed_at
    assert api.decision.model_changed_at == clock

    f1 = tmp_path / "a.html"
    f1.write_text("<p>one</p>", encoding="utf-8")
    rf = api.add_report_attachment(report.id, "Note.html", file_path=f1)
    assert rf.name == "Note.html"
    assert api.decision.model_changed_at == clock
    assert api.decision.report(report.id).instructions_changed_at == instr_clock
    assert len(api.decision.report(report.id).files) == 1
    first_att = rf.attachment_id

    f2 = tmp_path / "b.html"
    f2.write_text("<p>two</p>", encoding="utf-8")
    rf2 = api.add_report_attachment(report.id, "Note.html", file_path=f2)
    assert rf2.attachment_id != first_att
    assert first_att not in api.decision.attachment_bytes
    assert len(api.decision.report(report.id).files) == 1
    assert api.decision.attachment_bytes[rf2.attachment_id] == b"<p>two</p>"
    assert api.decision.model_changed_at == clock


def test_ordinary_attachment_touches_model() -> None:
    api = DecisionAPI()
    api.new("X")
    before = api.decision.model_changed_at
    api.add_attachment("notes.txt", b"hello", owner="model")
    assert api.decision.model_changed_at >= before
    # Force an earlier clock then touch via set_name
    api.decision.model_changed_at = "2000-01-01T00:00:00Z"
    api.set_name("Y")
    assert api.decision.model_changed_at > "2000-01-01T00:00:00Z"


def test_template_search_and_standard_catalog(tmp_path: Path) -> None:
    titles = [
        "Standard Report: Very High Level",
        "Standard Report: High Level",
        "Standard Report: Normal",
        "Standard Report: Detailed",
        "Standard Report: Extremely Detailed",
    ]
    system = [t for t in list_templates(user_dir=tmp_path) if t.kind == "system"]
    names = [t.name for t in system]
    for title in titles:
        assert title in names
    assert len([n for n in names if n.startswith("Standard Report:")]) == 5

    for tpl in system:
        if not tpl.name.startswith("Standard Report:"):
            continue
        level = tpl.name.split(": ", 1)[1]
        assert f"Standard Report — {level}.html" in tpl.body
        assert f"Standard Report — {level}.pdf" in tpl.body

    save_user_template(
        "Unique zebra phrase",
        "Body mentions arctic fox for search.",
        user_dir=tmp_path,
    )
    hits = search_templates("arctic fox", user_dir=tmp_path)
    assert any(t.name == "Unique zebra phrase" for t in hits)
    hits2 = search_templates("zebra", user_dir=tmp_path)
    assert any(t.name == "Unique zebra phrase" for t in hits2)


def test_cli_report_verbs(tmp_path: Path) -> None:
    path = tmp_path / "demo.smanp"
    assert main(["init", str(path), "--name", "Demo"]) == 0
    assert main(["add-report", str(path), "Brief"]) == 0
    assert main(["list-reports", str(path)]) == 0
    assert (
        main(
            [
                "set-report-instructions",
                str(path),
                "--report",
                "Brief",
                "--text",
                "# Brief\n\nGo.\n",
            ]
        )
        == 0
    )
    assert main(["report-instructions", str(path), "--report", "Brief"]) == 0
    out = tmp_path / "out.html"
    out.write_text("<p>ok</p>", encoding="utf-8")
    assert (
        main(
            [
                "add-report-attachment",
                str(path),
                "--report",
                "Brief",
                "--name",
                "Brief.html",
                "--file",
                str(out),
            ]
        )
        == 0
    )


def test_resolve_smanp_cli_from_ui_binary(tmp_path: Path) -> None:
    from smanp.reports.cli_path import remember_running_binary, resolve_smanp_cli

    ui = tmp_path / "smanp-ui"
    cli = tmp_path / "smanp"
    ui.write_text("#!/bin/sh\n", encoding="utf-8")
    cli.write_text("#!/bin/sh\n", encoding="utf-8")
    ui.chmod(0o755)
    cli.chmod(0o755)
    remember_running_binary(str(ui))
    assert resolve_smanp_cli() == str(cli.resolve())
    prompt = report_prompt(
        Decision.new("X"),
        Report(id="r", name="N", instructions="#\n", instructions_changed_at="t"),
        "/tmp/x.smanp",
    )
    assert str(cli.resolve()) in prompt


def test_rename_delete_report_no_clock_bump() -> None:
    api = DecisionAPI()
    api.new("X")
    clock = utc_now_iso()
    api.decision.model_changed_at = clock
    r = api.add_report("A", instructions="# A\n")
    api.rename_report(r.id, "B")
    assert api.decision.model_changed_at == clock
    api.remove_report(r.id)
    assert api.decision.model_changed_at == clock
    assert api.list_reports() == []


def test_subsecond_model_edit_invalidates_legacy_report():
    api = DecisionAPI()
    report = api.add_report("Legacy")
    file = api.add_report_attachment(report.id, "results", data=b"results")
    file.generated_at = report.instructions_changed_at = "2026-12-02T14:10:00Z"
    api.decision.model_changed_at = "2026-12-02T14:10:00.000001Z"
    assert api.get_report_status(report.id).kind == "model"
    file.generated_at = "2026-12-02T14:10:00.000002Z"
    assert api.get_report_status(report.id).kind == "current"
