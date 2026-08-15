"""Reprocess a previous run's cached HTML with current deterministic rules."""
from __future__ import annotations

import argparse
import sqlite3
from collections import Counter
from datetime import datetime
from pathlib import Path
from urllib.parse import urlsplit

from giveaway_finder.analysis.analyzer import analyze_page
from giveaway_finder.analysis.page_type import classify_page_type
from giveaway_finder.config import SOFIA, load_settings
from giveaway_finder.crawler.source_parsers import extract_page
from giveaway_finder.dedup import deduplicate_giveaways
from giveaway_finder.discovery.feeds import terms_link
from giveaway_finder.export.excel import export_workbook
from giveaway_finder.models import Classification, Eligibility, PageType, RunStats, Status


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("database", type=Path)
    parser.add_argument("--limit", type=int, default=0)
    parser.add_argument("--output", type=Path, default=Path("output/cached_validation.xlsx"))
    args = parser.parse_args()
    settings = load_settings()
    connection = sqlite3.connect(args.database)
    sql = "SELECT url, html FROM pages WHERE html IS NOT NULL AND length(html) > 100"
    if args.limit:
        sql += f" LIMIT {int(args.limit)}"
    rows = connection.execute(sql).fetchall()
    connection.close()
    stats = RunStats()
    giveaways = []
    rejected_types: dict[str, int] = {}
    domain_downloaded: Counter[str] = Counter()
    for url, html in rows:
        if not html or url.endswith((".xml", "/feed", "/feeds/posts/default")):
            continue
        stats.pages_downloaded += 1
        domain = (urlsplit(url).hostname or "").lower().removeprefix("www.")
        stats.domains.add(domain)
        domain_downloaded[domain] += 1
        page = extract_page(html, url)
        page_type, page_reason = classify_page_type(page.title, page.text, url, html)
        if page_type != PageType.CAMPAIGN:
            rejected_types[page_reason] = rejected_types.get(page_reason, 0) + 1
            if page_type in (PageType.GIVEAWAY_TOOL, PageType.SERVICE_PAGE):
                stats.giveaway_tools_rejected += 1
            if page_type in (PageType.GIVEAWAY_DIRECTORY, PageType.CAMPAIGN_LISTING, PageType.PROMOTION_LISTING):
                stats.giveaway_directories_rejected += 1
            continue
        host = (urlsplit(url).hostname or "").removeprefix("www.")
        trusted = any(host == domain or host.endswith("." + domain) for domain in (settings.trusted_giveaway_domains or []))
        item = analyze_page(page.title, page.text, url, source_name=page.organizer or host, source_type="cached_page", source_quality="TRUSTED_PORTAL" if trusted else "UNKNOWN", today=datetime.now(SOFIA).date(), likely_threshold=settings.likely_threshold, possible_threshold=settings.possible_threshold, page_type=page_type, page_type_reason=page_reason, regions=page.regions, trusted_domains=settings.trusted_giveaway_domains)
        item.terms_url = terms_link(html, url)
        if item.classification != Classification.NOT:
            giveaways.append(item)
    stats.potential_giveaways = len(giveaways)
    giveaways, stats.duplicates_removed = deduplicate_giveaways(giveaways)
    stats.expired = sum(g.status == Status.EXPIRED for g in giveaways)
    stats.not_eligible = sum(g.bulgaria_eligibility == Eligibility.NOT_ELIGIBLE for g in giveaways)
    stats.review = sum(g.needs_review and g.status != Status.EXPIRED and g.bulgaria_eligibility != Eligibility.NOT_ELIGIBLE for g in giveaways)
    stats.active = sum(g.status in (Status.ACTIVE, Status.UPCOMING) and not g.needs_review and g.bulgaria_eligibility != Eligibility.NOT_ELIGIBLE for g in giveaways)
    active_items = [g for g in giveaways if g.status in (Status.ACTIVE, Status.UPCOMING) and not g.needs_review and g.bulgaria_eligibility != Eligibility.NOT_ELIGIBLE]
    review_items = [g for g in giveaways if g.needs_review and g.status != Status.EXPIRED and g.bulgaria_eligibility != Eligibility.NOT_ELIGIBLE]
    for domain, fetched in domain_downloaded.items():
        items = [g for g in giveaways if (urlsplit(g.original_url).hostname or "").lower().removeprefix("www.") == domain]
        stats.domain_contributions[domain] = {
            "discovered": fetched, "fetched": fetched, "campaigns": len(items),
            "active": sum(g in active_items for g in items), "review": sum(g in review_items for g in items),
            "expired": sum(g.status == Status.EXPIRED for g in items),
            "not_eligible": sum(g.bulgaria_eligibility == Eligibility.NOT_ELIGIBLE for g in items),
            "yield_per_100": round(len(items) * 100 / fetched, 1) if fetched else 0.0,
            "novelty": "EXTERNAL",
        }
    stats.finished = datetime.now(SOFIA)
    for reason, count in rejected_types.items():
        stats.failures[f"Rejected page type: {reason}"] = count
    export_workbook(args.output, giveaways, stats, stats.finished.date())
    print(f"pages={stats.pages_downloaded} potential={stats.potential_giveaways} active={stats.active} review={stats.review} expired={stats.expired} not_eligible={stats.not_eligible} duplicates={stats.duplicates_removed} tools={stats.giveaway_tools_rejected} directories={stats.giveaway_directories_rejected}")
    print(args.output.resolve())


if __name__ == "__main__":
    main()
