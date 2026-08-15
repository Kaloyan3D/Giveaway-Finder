from datetime import date, datetime
from pathlib import Path

from openpyxl import load_workbook

from giveaway_finder.export.excel import export_workbook, safe_excel_text
from giveaway_finder.models import Eligibility, Giveaway, RunStats, SourceNovelty, Status


def test_formula_injection_protection():
    assert safe_excel_text("=HYPERLINK('bad')").startswith("'")
    assert safe_excel_text("+1+1").startswith("'")
    assert safe_excel_text("normal") == "normal"


def test_export_has_required_sheets_and_hyperlink():
    item = Giveaway("Активна игра", "https://example.bg/game", organizer="Example", deadline=date(2026, 8, 31), status=Status.ACTIVE, bulgaria_eligibility=Eligibility.ELIGIBLE, giveaway_score=80)
    stats = RunStats(started=datetime(2026, 8, 13)); stats.finished = datetime(2026, 8, 13, 1)
    path = export_workbook(Path("output/test_excel_result.xlsx"), [item], stats, date(2026, 8, 13))
    workbook = load_workbook(path)
    assert workbook.sheetnames == ["New - External", "Active Giveaways", "External - Needs Review", "Needs Review", "Expired", "Run Summary"]
    assert workbook["Active Giveaways"]["Q2"].hyperlink.target == "https://example.bg/game"
    assert workbook["Active Giveaways"]["A2"].value == "EXTERNAL"
    assert workbook["New - External"].max_row == 2


def test_social_review_is_exported_to_external_review():
    item = Giveaway("Instagram Giveaway", "https://instagram.com/p/abc", source_novelty=SourceNovelty.SOCIAL, platform="Instagram", needs_review=True, review_reason="deadline unknown; Inaccessible social page")
    stats = RunStats(started=datetime(2026, 8, 13)); stats.finished = datetime(2026, 8, 13, 1)
    path = export_workbook(Path("output/test_excel_social.xlsx"), [item], stats, date(2026, 8, 13))
    workbook = load_workbook(path)
    sheet = workbook["External - Needs Review"]
    assert sheet["A2"].value == "SOCIAL"
    assert sheet["B2"].value == "Instagram"
    assert "Inaccessible social page" in sheet["H2"].value
    assert sheet["N2"].hyperlink.target == "https://instagram.com/p/abc"
