from __future__ import annotations

from datetime import date, datetime
from pathlib import Path
from typing import Iterable

from openpyxl import Workbook
from openpyxl.formatting.rule import ColorScaleRule
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from ..models import Giveaway, RunStats, SourceNovelty, Status


def safe_excel_text(value):
    if isinstance(value, str) and value.startswith(("=", "+", "-", "@")):
        return "'" + value
    return value


ACTIVE_HEADERS = ["Source Novelty", "Score", "Title", "Organizer", "Prize", "Deadline", "Days Remaining", "Bulgaria Eligibility", "Eligibility Reason", "Purchase Required", "Minimum Purchase BGN", "Participation Requirements", "Minimum Age", "Platform", "Source", "Source Quality", "Primary URL", "Other Sources", "Terms URL", "Confidence", "Query Type", "Found From Query", "Discovery Provider"]
REVIEW_HEADERS = ["Source Novelty", "Platform", "Title", "Search Snippet", "Possible Prize", "Possible Deadline", "Bulgaria Eligibility", "Review Category", "Review Reason", "Deadline Evidence", "Eligibility Evidence", "Classification Reason", "Source", "URL", "Relevance Score", "Query Type", "Found From Query", "Discovery Provider"]


def _active_row(item: Giveaway, today: date) -> list:
    return [item.source_novelty.value, item.giveaway_score, item.title, item.organizer, item.prize, item.deadline, (item.deadline - today).days if item.deadline else None, item.bulgaria_eligibility.value, item.eligibility_reason, item.purchase_required, item.minimum_purchase_bgn, item.participation_requirements, item.minimum_age, item.platform, item.source_name, item.source_quality, item.original_url, "\n".join(item.other_sources), item.terms_url, item.confidence, item.found_from_query_type, item.found_from_query, item.discovery_provider]


def review_category(item: Giveaway) -> str:
    reason = item.review_reason.lower()
    categories: list[str] = []
    if "social" in reason and ("inaccessible" in reason or "manual verification" in reason): categories.append("Inaccessible social page")
    if "rules" in reason and "inaccessible" in reason: categories.append("Inaccessible rules")
    if item.original_url.lower().endswith(".pdf") or "pdf" in reason: categories.append("PDF rules")
    if "deadline unknown" in reason: categories.append("Unknown deadline")
    if "eligibility unclear" in reason: categories.append("Unclear eligibility")
    if "weak giveaway relevance" in reason: categories.append("Weak campaign evidence")
    if "conflicting dates" in reason: categories.append("Conflicting dates")
    if "page inaccessible" in reason and "social" not in reason: categories.append("Page inaccessible")
    return "; ".join(dict.fromkeys(categories)) or "Manual verification needed"


def _review_row(item: Giveaway) -> list:
    return [item.source_novelty.value, item.platform, item.title, item.description, item.prize, item.deadline, item.bulgaria_eligibility.value, review_category(item), item.review_reason, item.deadline_evidence, item.eligibility_reason, item.classification_reason, item.source_name, item.original_url, item.relevance_score, item.found_from_query_type, item.found_from_query, item.discovery_provider]


def _format_sheet(sheet, widths: dict[int, int] | None = None) -> None:
    fill = PatternFill("solid", fgColor="1F4E78")
    for cell in sheet[1]:
        cell.font = Font(color="FFFFFF", bold=True)
        cell.fill = fill
        cell.alignment = Alignment(wrap_text=True, vertical="top")
    sheet.freeze_panes = "A2"
    sheet.auto_filter.ref = sheet.dimensions
    for row in sheet.iter_rows(min_row=2):
        for cell in row:
            cell.alignment = Alignment(vertical="top", wrap_text=True)
            if isinstance(cell.value, str):
                cell.value = safe_excel_text(cell.value)
    for index in range(1, sheet.max_column + 1):
        observed = max((len(str(sheet.cell(row, index).value or "")) for row in range(1, min(sheet.max_row, 100) + 1)), default=10)
        sheet.column_dimensions[get_column_letter(index)].width = (widths or {}).get(index, min(max(observed + 2, 10), 45))
    sheet.row_dimensions[1].height = 32


def export_workbook(path: Path, giveaways: list[Giveaway], stats: RunStats, today: date | None = None) -> Path:
    today = today or date.today()
    path.parent.mkdir(parents=True, exist_ok=True)
    workbook = Workbook()
    active = [g for g in giveaways if g.status in (Status.ACTIVE, Status.UPCOMING) and not g.needs_review and g.bulgaria_eligibility.value != "NOT_ELIGIBLE"]
    review = [g for g in giveaways if g.needs_review and g.status != Status.EXPIRED and g.bulgaria_eligibility.value != "NOT_ELIGIBLE"]
    novelty_order = {SourceNovelty.EXTERNAL: 0, SourceNovelty.SOCIAL: 1, SourceNovelty.KNOWN: 2}
    source_role_order = {"OFFICIAL": 0, "OFFICIAL_RULES": 0, "OFFICIAL_SOCIAL": 1, "SEARCH_SNIPPET": 1, "SECONDARY": 2, "SEARCH_RESULT": 2, "TRUSTED_PORTAL": 3, "AGGREGATOR": 3, "UNKNOWN": 4}
    active_sort = lambda g: (source_role_order.get(g.source_quality, 4), novelty_order.get(g.source_novelty, 9), -g.giveaway_score, g.deadline or date.max)

    external_sheet = workbook.active
    external_sheet.title = "New - External"
    external_sheet.append(ACTIVE_HEADERS)
    for item in sorted((g for g in active if g.source_novelty != SourceNovelty.KNOWN), key=active_sort):
        external_sheet.append(_active_row(item, today))
    _format_sheet(external_sheet, {1: 16, 3: 42, 5: 35, 9: 45, 12: 42, 17: 48, 18: 48, 19: 48, 22: 38})
    _format_active_links(external_sheet)

    active_sheet = workbook.create_sheet("Active Giveaways")
    active_sheet.append(ACTIVE_HEADERS)
    for item in sorted(active, key=active_sort):
        active_sheet.append(_active_row(item, today))
    _format_sheet(active_sheet, {1: 16, 3: 42, 5: 35, 9: 45, 12: 42, 17: 48, 18: 48, 19: 48, 22: 38})
    _format_active_links(active_sheet)

    external_review = workbook.create_sheet("External - Needs Review")
    external_review.append(REVIEW_HEADERS)
    for item in sorted((g for g in review if g.source_novelty != SourceNovelty.KNOWN), key=lambda g: -g.relevance_score):
        external_review.append(_review_row(item))
    _format_sheet(external_review, {1: 16, 2: 14, 3: 42, 4: 52, 5: 35, 8: 30, 9: 42, 10: 48, 11: 42, 12: 42, 14: 52, 17: 38})
    _format_review_links(external_review)

    review_sheet = workbook.create_sheet("Needs Review")
    review_sheet.append(REVIEW_HEADERS)
    for item in sorted(review, key=lambda g: (novelty_order.get(g.source_novelty, 9), -g.relevance_score)):
        review_sheet.append(_review_row(item))
    _format_sheet(review_sheet, {1: 16, 2: 14, 3: 42, 4: 52, 5: 35, 8: 30, 9: 42, 10: 48, 11: 42, 12: 42, 14: 52, 17: 38})
    _format_review_links(review_sheet)

    expired_sheet = workbook.create_sheet("Expired")
    expired_sheet.append(["Title", "Deadline", "Eligibility", "Source", "URL", "Relevance Score"])
    for item in sorted((g for g in giveaways if g.status == Status.EXPIRED), key=lambda g: g.deadline or date.min, reverse=True):
        expired_sheet.append([item.title, item.deadline, item.bulgaria_eligibility.value, item.source_name, item.original_url, item.relevance_score])
    _format_sheet(expired_sheet, {1: 42, 5: 52})
    for row in range(2, expired_sheet.max_row + 1):
        expired_sheet.cell(row, 2).number_format = "yyyy-mm-dd"
        cell = expired_sheet.cell(row, 5)
        if cell.value:
            cell.hyperlink = str(cell.value)
            cell.style = "Hyperlink"

    summary = workbook.create_sheet("Run Summary")
    summary.append(["Metric", "Value"])
    def excel_datetime(value: datetime) -> datetime:
        return value.replace(tzinfo=None) if value.tzinfo else value
    values = [
        ("Run started", excel_datetime(stats.started)), ("Run finished", excel_datetime(stats.finished or datetime.now())), ("Search queries", stats.queries),
        ("Search results discovered", stats.search_results), ("Unique URLs", stats.unique_urls), ("Pages downloaded", stats.pages_downloaded),
        ("Pages failed", stats.pages_failed), ("Potential giveaways", stats.potential_giveaways), ("Active Bulgaria giveaways", stats.active),
        ("Needs review", stats.review), ("Expired giveaways", stats.expired), ("Not eligible", stats.not_eligible),
        ("Duplicates removed", stats.duplicates_removed), ("Domains visited", len(stats.domains)),
        ("External active", stats.external_active), ("Known-source-only active", stats.known_active),
        ("External needs review", stats.external_review), ("Social candidates", stats.social_candidates),
        ("Social needs review", stats.social_review), ("Unique external domains", stats.unique_external_domains),
        ("Invalid URLs skipped", stats.invalid_urls_skipped), ("Robots failures", stats.robots_failures),
        ("Giveaway tools rejected", stats.giveaway_tools_rejected),
        ("Giveaway directories rejected", stats.giveaway_directories_rejected),
        ("Low-yield domain expansions suppressed", stats.low_yield_expansions_suppressed),
        ("Useful candidates per 100 downloaded pages", round(stats.potential_giveaways * 100 / stats.pages_downloaded, 1) if stats.pages_downloaded else 0.0),
    ]
    for row in values:
        summary.append(row)
    for reason, count in sorted(stats.failures.items()):
        summary.append((f"Failure: {reason}", count))
    for source, count in sorted(stats.discovered_by_source.items()):
        summary.append((f"URLs discovered from: {source}", count))
    summary.append([])
    summary.append(["Domain", "Discovered URLs", "Pages Fetched", "Campaigns Found", "Active", "Needs Review", "Expired", "Not Eligible", "Yield / 100 Fetched", "Novelty"])
    for domain, contribution in sorted(stats.domain_contributions.items(), key=lambda pair: (-int(pair[1].get("campaigns", 0)), -int(pair[1].get("discovered", 0)), pair[0])):
        summary.append([domain, contribution.get("discovered", 0), contribution.get("fetched", 0), contribution.get("campaigns", 0), contribution.get("active", 0), contribution.get("review", 0), contribution.get("expired", 0), contribution.get("not_eligible", 0), contribution.get("yield_per_100", 0.0), contribution.get("novelty", "")])
    summary.append([])
    summary.append(["Query", "Query Type", "URLs", "Campaigns", "External Campaigns"])
    for query, performance in sorted(stats.query_performance.items(), key=lambda pair: (-int(pair[1].get("external", 0)), -int(pair[1].get("campaigns", 0)), pair[0])):
        summary.append([query, performance.get("type", ""), performance.get("urls", 0), performance.get("campaigns", 0), performance.get("external", 0)])
    _format_sheet(summary, {1: 38, 2: 28, 9: 20})
    workbook.save(path)
    return path


def _format_active_links(sheet) -> None:
    if sheet.max_row > 1:
        sheet.conditional_formatting.add(f"B2:B{sheet.max_row}", ColorScaleRule(start_type="min", start_color="F8696B", end_type="max", end_color="63BE7B"))
        for row in range(2, sheet.max_row + 1):
            for column in (17, 19):
                cell = sheet.cell(row, column)
                if cell.value:
                    cell.hyperlink = str(cell.value)
                    cell.style = "Hyperlink"
            sheet.cell(row, 6).number_format = "yyyy-mm-dd"


def _format_review_links(sheet) -> None:
    for row in range(2, sheet.max_row + 1):
        cell = sheet.cell(row, 14)
        if cell.value:
            cell.hyperlink = str(cell.value)
            cell.style = "Hyperlink"
        sheet.cell(row, 6).number_format = "yyyy-mm-dd"
