"""Run against a real, offline Chrome installation when available."""

import json
import shutil

import pytest

from smanp.library import DecisionAPI
from smanp.survey.html import render_html
from test_optional_examples import ROOT, _hierarchy, _install


@pytest.fixture(scope="module")
def browser():
    playwright = pytest.importorskip("playwright.sync_api")
    executable = shutil.which("google-chrome") or shutil.which("chromium")
    if not executable:
        pytest.skip("Install Chrome or Chromium for offline survey verification")
    with playwright.sync_playwright() as driver:
        instance = driver.chromium.launch(executable_path=executable, headless=True)
        yield instance
        instance.close()


@pytest.mark.parametrize(
    "name,method",
    [
        ("ai_markdown", "examples.ai-markdown:markdown"),
        ("simos", "examples.simos:simos"),
        ("macbeth", "examples.macbeth:macbeth"),
        ("roc", "examples.roc:roc"),
    ],
)
def test_offline_roundtrip(browser, tmp_path, monkeypatch, name, method):
    monkeypatch.setattr(
        "smanp.storage.approvals.approval_path", lambda: tmp_path / "grants.db"
    )
    _install(ROOT / name.replace("_", "-"), tmp_path, None)
    api = DecisionAPI()
    key, ids = _hierarchy(api, ("A", "B", "C"))
    api.set_comparison_method(key, method)
    page_file = tmp_path / "survey.html"
    page_file.write_text(render_html(api.build_survey()), encoding="utf-8")
    context = browser.new_context(offline=True, accept_downloads=True)
    page = context.new_page()
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.on(
        "request",
        lambda req: (
            errors.append(req.url) if req.url.startswith(("http:", "https:")) else None
        ),
    )
    page.set_default_timeout(2500)

    def click(text):
        page.get_by_role("button", name=text, exact=True).click()

    try:
        page.goto(page_file.as_uri())
        assert not errors
        page.fill("#pname", "Researcher")
        click("Start")
        assert not errors
        if name == "ai_markdown":
            page.locator("textarea").fill("  A over B\n<untrusted>  ")
        elif name == "simos":
            page.get_by_text("Move up", exact=True).first.click()
            page.get_by_label("Tie with previous").last.check()
            page.get_by_label("White cards after rank 1").fill("2")
            click("Confirm ranking")
        elif name == "macbeth":
            for index in range(3):
                page.locator("select:has(option[value=equal])").nth(
                    index
                ).select_option("equal")
        else:
            click("Keep this order")
        click("Review")
        with page.expect_download() as download:
            click("Save response file")
        response = json.loads(download.value.path().read_bytes())
        answer = response["answers"][key]
        if name == "ai_markdown":
            assert answer == {"markdown": "  A over B\n<untrusted>  "}
        if name == "simos":
            assert answer["white_cards"] == [2]
            assert answer["ranks"] == [[ids[1]], [ids[0], ids[2]]]
        api.import_survey_response(response)
        assert not errors
    finally:
        context.close()
