from __future__ import annotations

import asyncio
import logging
import re
from collections import Counter, deque
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from urllib.parse import urljoin, urlsplit

from ..analysis.analyzer import analyze_page
from ..analysis.page_type import classify_page_type
from ..cache import Cache
from ..config import SOFIA, load_query_specs, load_settings, load_sources
from ..crawler.source_parsers import extract_page
from ..crawler.fetcher import EthicalFetcher
from ..dedup import deduplicate_giveaways
from ..discovery.feeds import feed_links, parse_feed, parse_sitemap, relevant_links, terms_link
from ..discovery.efficiency import domain_expansion_budget, search_result_expansion_worthy
from ..discovery.search import discover_search
from ..discovery.social import is_likely_social_campaign_url, is_social_url, social_platform, source_novelty, strong_search_giveaway
from ..export.excel import export_workbook
from ..models import Classification, Eligibility, Giveaway, PageType, RunStats, SearchResult, SourceNovelty, Status
from ..paths import bundled_root, ensure_runtime_dirs
from ..url_utils import canonicalize_url


@dataclass(slots=True)
class RunResult:
    giveaways: list[Giveaway]
    stats: RunStats
    output_path: Path
    cancelled: bool = False


def setup_logging() -> Path:
    root = ensure_runtime_dirs()
    logs = root / "logs"
    for old in sorted(logs.glob("giveaway_finder_*.log"), reverse=True)[10:]:
        try: old.unlink()
        except OSError: pass
    path = logs / f"giveaway_finder_{datetime.now(SOFIA):%Y-%m-%d}.log"
    logging.basicConfig(filename=path, level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s", encoding="utf-8", force=True)
    return path


def build_snippet_review_candidate(result: SearchResult, url: str, settings, *, inaccessible: bool) -> Giveaway | None:
    social = is_social_url(url)
    indexed_text = f"{result.title}\n{result.snippet}"
    foreign_only_hint = bool(re.search(r"\b(?:united states|u\.s\.|usa|america(?:n)?|united kingdom|canada|australia)\b", indexed_text, re.I))
    bulgarian_hint = bool(re.search(r"(?:българ|\bBGN\b|\bлв\.?\b)", indexed_text, re.I)) or (urlsplit(url).hostname or "").lower().endswith(".bg")
    if not social and foreign_only_hint and not bulgarian_hint:
        return None
    if social and (not is_likely_social_campaign_url(url) or not strong_search_giveaway(result.title, result.snippet, social=True)):
        return None
    if not social and not strong_search_giveaway(result.title, result.snippet):
        return None
    page_type, page_reason = classify_page_type(result.title, result.snippet, url)
    if not social and page_type != PageType.CAMPAIGN:
        return None
    item = analyze_page(result.title, "", url, snippet=result.snippet, query=result.query, source_name=result.platform or result.provider, source_type="search_result", source_quality="SEARCH_SNIPPET" if inaccessible else "OFFICIAL_SOCIAL" if social else "SEARCH_RESULT", likely_threshold=settings.likely_threshold, possible_threshold=settings.possible_threshold, page_type=PageType.CAMPAIGN if social else page_type, page_type_reason=page_reason, trusted_domains=settings.trusted_giveaway_domains)
    if item.classification == Classification.NOT:
        item.classification = Classification.POSSIBLE
        item.classification_reason = "Strong complementary giveaway signals in indexed search title/snippet"
        item.relevance_score = max(item.relevance_score, settings.possible_threshold)
    item.needs_review = True
    reason = "Inaccessible social page" if social and inaccessible else "Social page requires manual verification" if social else "Page inaccessible"
    item.review_reason = "; ".join(dict.fromkeys(filter(None, (*item.review_reason.split("; "), reason))))
    item.source_novelty = source_novelty(url, settings.known_customer_domains)
    item.platform = result.platform or social_platform(url) or "Web"
    item.found_from_query_type = result.query_type
    item.discovery_provider = result.provider
    return item


async def run_search(*, deep: bool = False, force_fresh: bool = False, progress=lambda phase, message, counters: None, cancelled=lambda: False, demo: bool = False) -> RunResult:
    root = ensure_runtime_dirs()
    setup_logging()
    settings = load_settings()
    if deep:
        settings.max_pages_per_run = min(settings.max_pages_per_run * 2, 1500)
        settings.max_pages_per_domain = min(settings.max_pages_per_domain * 2, 60)
    stats = RunStats()
    cache = Cache(root / "data" / "giveaway_finder.db")
    all_results: list[SearchResult] = []
    giveaways: list[Giveaway] = []

    def decorate(item: Giveaway, result: SearchResult, url: str) -> Giveaway:
        item.source_novelty = source_novelty(url, settings.known_customer_domains)
        item.platform = result.platform or social_platform(url) or "Web"
        item.found_from_query_type = result.query_type
        item.discovery_provider = result.provider
        return item

    def report(phase: str, message: str = "") -> None:
        logging.info("%s: %s", phase, message)
        progress(phase, message, {"urls": stats.unique_urls, "pages": stats.pages_downloaded + stats.pages_failed, "giveaways": stats.potential_giveaways, "errors": stats.pages_failed})

    try:
        if demo:
            report("1/6 Loading demo", "Processing offline fixture pages")
            fixture_root = bundled_root() / "fixtures" if getattr(__import__("sys"), "frozen", False) else root / "fixtures"
            for fixture in sorted(fixture_root.glob("*.html")):
                html = fixture.read_text(encoding="utf-8")
                content = extract_page(html, f"fixture://{fixture.name}")
                all_results.append(SearchResult(f"fixture://{fixture.name}", content.title, content.text, "offline demo", "fixture"))
        else:
            queries = load_query_specs(deep, settings.known_customer_domains)
            stats.queries = len(queries)
            report("1/6 Searching", f"Starting {len(queries)} configured queries")
            search_results, failures = await discover_search(queries, settings.search_providers or [], settings.max_search_results_per_query, lambda msg: report("1/6 Searching", msg), cancelled)
            rejected_social = sum(r.query_type == "social" and not is_likely_social_campaign_url(r.url) for r in search_results)
            if rejected_social:
                logging.info("SEARCH_FILTER rejected_non_social_results_for_social_queries=%s", rejected_social)
            search_results = [r for r in search_results if r.query_type != "social" or is_likely_social_campaign_url(r.url)]
            all_results.extend(search_results)
            stats.failures.update(failures)
            if not search_results and queries and not cancelled():
                report("1/6 Searching", "Warning: internet access or public search providers appear unavailable; continuing with known sources.")
            for source in load_sources():
                all_results.append(SearchResult(source["url"], source.get("name", ""), provider=source.get("type", "page"), query_type="known-source"))
        stats.search_results = len(all_results)

        report("2/6 Deduplicating URLs", f"Discovered {len(all_results)} result references")
        by_url: dict[str, SearchResult] = {}
        def source_bucket(result: SearchResult) -> str:
            if result.query and result.provider in ("duckduckgo", "bing"):
                return "search"
            if result.provider in ("rss",): return "RSS"
            if result.provider in ("sitemap", "sitemap_entry"): return "sitemap"
            if result.provider == "internal_link": return "internal link"
            return "known source"
        def record_source(name: str) -> None:
            stats.discovered_by_source[name] = stats.discovered_by_source.get(name, 0) + 1
        def validate_discovered_url(raw_url: object, result: SearchResult, *, base_url: str | None = None, parent_page: str = "", discovery_type: str = "") -> str | None:
            try:
                attempted = urljoin(base_url, raw_url) if base_url and isinstance(raw_url, str) else str(raw_url)
            except (TypeError, ValueError):
                attempted = None
            resolved = canonicalize_url(raw_url, base_url)
            if not resolved:
                stats.invalid_urls_skipped += 1
                stats.failures["invalid_url"] = stats.failures.get("invalid_url", 0) + 1
                logging.warning(
                    "INVALID_DISCOVERED_URL raw=%r base=%r resolved=%r canonical=%r source=%r discovery_type=%r parent_page=%r query=%r",
                    raw_url, base_url, attempted, resolved, result.provider, discovery_type or result.query_type, parent_page, result.query,
                )
            return resolved
        for result in all_results:
            if result.url.startswith("fixture://"):
                by_url[result.url] = result
                record_source("fixture")
            else:
                normalized = validate_discovered_url(result.url, result, discovery_type="initial")
                if not normalized:
                    continue
                if normalized not in by_url:
                    by_url[normalized] = result
                    record_source(source_bucket(result))
                elif not by_url[normalized].query and result.query:
                    by_url[normalized] = result
        # Probe a bounded number of discovered domains for public sitemaps.
        if not demo:
            expansion_domains: list[str] = []
            for url, candidate in by_url.items():
                if not url.startswith("http") or is_social_url(url):
                    continue
                direct_source = candidate.query_type == "known-source" or candidate.provider not in ("duckduckgo", "bing")
                if direct_source or search_result_expansion_worthy(candidate):
                    expansion_domains.append(urlsplit(url).netloc)
                else:
                    stats.low_yield_expansions_suppressed += 1
                    logging.info("SEARCH_DOMAIN_EXPANSION_SUPPRESSED url=%r title=%r query=%r provider=%r", url, candidate.title, candidate.query, candidate.provider)
            domains = list(dict.fromkeys(expansion_domains))[:20]
            for domain in domains:
                sitemap_result = SearchResult(f"https://{domain}/sitemap.xml", provider="sitemap")
                sitemap = validate_discovered_url(sitemap_result.url, sitemap_result, discovery_type="sitemap_probe")
                if not sitemap:
                    continue
                if sitemap not in by_url:
                    by_url[sitemap] = sitemap_result
                    record_source("sitemap")
        def queue_priority(pair: tuple[str, SearchResult]) -> tuple[int, int]:
            _, result = pair
            family = {"external-discovery": 0, "social": 1, "known-source": 2, "general": 3}.get(result.query_type, 2)
            provider = 0 if result.provider == "duckduckgo" else 1 if result.provider == "bing" else 2
            return family, provider
        queue = deque(sorted(by_url.items(), key=queue_priority))
        stats.unique_urls = len(queue)
        per_domain: Counter[str] = Counter()
        domain_downloaded: Counter[str] = Counter()
        expansion_enqueued: Counter[str] = Counter()
        domain_history: dict[str, tuple[int, int]] = {}
        seen = set(by_url)
        def enqueue_discovered(raw_url: object, result: SearchResult, *, base_url: str, parent_page: str, discovery_type: str, bucket: str) -> bool:
            resolved = validate_discovered_url(raw_url, result, base_url=base_url, parent_page=parent_page, discovery_type=discovery_type)
            if not resolved or resolved in seen:
                return False
            host = (urlsplit(resolved).hostname or "").lower()
            if discovery_type in {"sitemap_entry", "sitemap_index", "internal_link", "rss_entry", "rss_feed"}:
                history = domain_history.setdefault(host, cache.domain_history(host))
                trusted = any(host == domain or host.endswith("." + domain) for domain in (*settings.trusted_giveaway_domains, *settings.known_customer_domains))
                budget = settings.max_pages_per_domain if trusted else domain_expansion_budget(*history, settings.max_pages_per_domain)
                if expansion_enqueued[host] >= budget:
                    stats.low_yield_expansions_suppressed += 1
                    logging.info("DOMAIN_EXPANSION_SUPPRESSED domain=%r checked=%s found=%s budget=%s url=%r source=%r", host, history[0], history[1], budget, resolved, discovery_type)
                    return False
                expansion_enqueued[host] += 1
            result.url = resolved
            seen.add(resolved)
            queue.append((resolved, result))
            record_source(bucket)
            return True

        if demo:
            report("3/6 Processing fixtures")
            for url, result in queue:
                page_type, page_reason = classify_page_type(result.title, result.snippet, url)
                item = decorate(analyze_page(result.title, result.snippet, url, query=result.query, source_name="Demo fixture", source_type="fixture", source_quality="OFFICIAL", likely_threshold=settings.likely_threshold, possible_threshold=settings.possible_threshold, page_type=page_type, page_type_reason=page_reason, trusted_domains=settings.trusted_giveaway_domains), result, url)
                if item.classification != Classification.NOT:
                    giveaways.append(item)
                elif page_type in (PageType.GIVEAWAY_TOOL, PageType.SERVICE_PAGE):
                    stats.giveaway_tools_rejected += 1
                elif page_type in (PageType.GIVEAWAY_DIRECTORY, PageType.CAMPAIGN_LISTING, PageType.PROMOTION_LISTING):
                    stats.giveaway_directories_rejected += 1
        else:
            async with EthicalFetcher(settings) as fetcher:
                processed = 0
                while queue and processed < settings.max_pages_per_run and not cancelled():
                    batch: list[tuple[str, SearchResult]] = []
                    while queue and len(batch) < settings.max_concurrency:
                        url, result = queue.popleft()
                        host = (urlsplit(url).hostname or "").lower()
                        if per_domain[host] < settings.max_pages_per_domain:
                            per_domain[host] += 1
                            batch.append((url, result))
                    if not batch:
                        continue
                    report("3/6 Downloading pages", f"Processing page {processed + 1} of up to {min(stats.unique_urls, settings.max_pages_per_run)}")
                    async def load(url: str):
                        cached = None if force_fresh else cache.get(url, settings.cache_ttl_hours)
                        if cached is not None:
                            return url, cached, "", 200, url
                        fetched = await fetcher.fetch(url)
                        if fetched.html:
                            cache.put(url, fetched.html, fetched.status_code)
                        return url, fetched.html, fetched.error, fetched.status_code, fetched.final_url or url
                    fetched_batch = await asyncio.gather(*(load(url) for url, _ in batch), return_exceptions=True)
                    for (url, result), outcome in zip(batch, fetched_batch):
                        processed += 1
                        stats.domains.add(urlsplit(url).hostname or "")
                        if isinstance(outcome, Exception):
                            stats.pages_failed += 1
                            stats.failures["page_fetch_exception"] = stats.failures.get("page_fetch_exception", 0) + 1
                            try:
                                raise outcome
                            except Exception:
                                logging.exception("PAGE_PROCESSING_FAILED url=%r source=%r query=%r phase=fetch", url, result.provider, result.query)
                            continue
                        _, html, error, _, final_url = outcome
                        page_url = validate_discovered_url(final_url, result, base_url=url, parent_page=url, discovery_type="redirect")
                        if not page_url:
                            stats.pages_failed += 1
                            continue
                        if not html:
                            stats.pages_failed += 1
                            stats.failures[error or "empty_page"] = stats.failures.get(error or "empty_page", 0) + 1
                            if result.snippet:
                                item = build_snippet_review_candidate(result, page_url, settings, inaccessible=True)
                                if item:
                                    giveaways.append(item)
                            continue
                        stats.pages_downloaded += 1
                        domain_downloaded[(urlsplit(page_url).hostname or "").lower().removeprefix("www.")] += 1
                        try:
                            if result.provider == "sitemap" or "sitemap" in page_url.lower():
                                urls, indexes = parse_sitemap(html, page_url)
                                for link in urls:
                                    enqueue_discovered(link, SearchResult(str(link), provider="sitemap_entry"), base_url=page_url, parent_page=page_url, discovery_type="sitemap_entry", bucket="sitemap")
                                for link in indexes:
                                    enqueue_discovered(link, SearchResult(str(link), provider="sitemap"), base_url=page_url, parent_page=page_url, discovery_type="sitemap_index", bucket="sitemap")
                                continue
                            if result.provider == "rss":
                                for feed_result in parse_feed(html, page_url):
                                    enqueue_discovered(feed_result.url, feed_result, base_url=page_url, parent_page=page_url, discovery_type="rss_entry", bucket="RSS")
                                continue
                            content = extract_page(html, page_url)
                            page_type, page_reason = classify_page_type(content.title or result.title, content.text, page_url, html)
                            internal_urls = relevant_links(html, page_url, 20)
                            discovered_feeds = feed_links(html, page_url)
                        except Exception:
                            stats.pages_failed += 1
                            stats.failures["page_processing_exception"] = stats.failures.get("page_processing_exception", 0) + 1
                            logging.exception("PAGE_PROCESSING_FAILED url=%r source=%r query=%r phase=parse", page_url, result.provider, result.query)
                            continue
                        # Listing/category/utility pages remain crawlable but are never exportable campaigns.
                        expansion_page_types = {PageType.CAMPAIGN, PageType.CAMPAIGN_LISTING, PageType.GIVEAWAY_DIRECTORY, PageType.PROMOTION_LISTING, PageType.CATEGORY}
                        if page_type in expansion_page_types:
                            for link in internal_urls:
                                if len(seen) < settings.max_pages_per_run * 2:
                                    enqueue_discovered(link, SearchResult(str(link), provider="internal_link"), base_url=page_url, parent_page=page_url, discovery_type="internal_link", bucket="internal link")
                            for link in discovered_feeds:
                                enqueue_discovered(link, SearchResult(str(link), provider="rss"), base_url=page_url, parent_page=page_url, discovery_type="rss_feed", bucket="RSS")
                        try:
                            if page_type != PageType.CAMPAIGN:
                                if page_type in (PageType.GIVEAWAY_TOOL, PageType.SERVICE_PAGE):
                                    stats.giveaway_tools_rejected += 1
                                if page_type in (PageType.GIVEAWAY_DIRECTORY, PageType.CAMPAIGN_LISTING, PageType.PROMOTION_LISTING):
                                    stats.giveaway_directories_rejected += 1
                                if result.snippet and is_social_url(page_url):
                                    item = build_snippet_review_candidate(result, page_url, settings, inaccessible=False)
                                    if item:
                                        giveaways.append(item)
                                        cache.record_domain(page_url, True)
                                        continue
                                logging.info("REJECT NOT_GIVEAWAY reason=%s url=%s", page_reason, page_url)
                                cache.record_domain(page_url, False)
                                continue
                            host = (urlsplit(page_url).hostname or "").removeprefix("www.")
                            is_trusted = any(host == domain or host.endswith("." + domain) for domain in (settings.trusted_giveaway_domains or []))
                            source_quality = "TRUSTED_PORTAL" if is_trusted else "OFFICIAL" if result.provider not in ("duckduckgo", "bing") else "OFFICIAL"
                            item = decorate(analyze_page(content.title or result.title, content.text, page_url, snippet=result.snippet, query=result.query, source_name=content.organizer or result.platform or result.provider, source_type=result.provider or "page", source_quality="OFFICIAL_SOCIAL" if is_social_url(page_url) else source_quality, likely_threshold=settings.likely_threshold, possible_threshold=settings.possible_threshold, page_type=page_type, page_type_reason=page_reason, regions=content.regions, trusted_domains=settings.trusted_giveaway_domains), result, page_url)
                            item.terms_url = terms_link(html, page_url)
                            found = item.classification != Classification.NOT
                            cache.record_domain(page_url, found)
                            if found:
                                giveaways.append(item)
                                state = "REVIEW" if item.needs_review else "ACTIVE" if item.status in (Status.ACTIVE, Status.UPCOMING) else item.status.value
                                logging.info('%s deadline_source="%s" url=%s', state, item.deadline_evidence, page_url)
                            elif item.bulgaria_eligibility == Eligibility.NOT_ELIGIBLE:
                                logging.info("REJECT NOT_ELIGIBLE reason=%s url=%s", item.eligibility_reason, page_url)
                        except Exception:
                            stats.pages_failed += 1
                            stats.failures["page_processing_exception"] = stats.failures.get("page_processing_exception", 0) + 1
                            logging.exception("PAGE_PROCESSING_FAILED url=%r source=%r query=%r phase=analyze", page_url, result.provider, result.query)
                            continue
                    stats.unique_urls = len(seen)
                stats.robots_failures += fetcher.robots_failures

        report("4/6 Analyzing", f"Found {len(giveaways)} potential campaigns")
        stats.potential_giveaways = len(giveaways)
        report("5/6 Deduplicating giveaways")
        giveaways, stats.duplicates_removed = deduplicate_giveaways(giveaways)
        stats.expired = sum(g.status == Status.EXPIRED for g in giveaways)
        stats.not_eligible = sum(g.bulgaria_eligibility == Eligibility.NOT_ELIGIBLE for g in giveaways)
        stats.review = sum(g.needs_review and g.status != Status.EXPIRED and g.bulgaria_eligibility != Eligibility.NOT_ELIGIBLE for g in giveaways)
        stats.active = sum(g.status in (Status.ACTIVE, Status.UPCOMING) and not g.needs_review and g.bulgaria_eligibility != Eligibility.NOT_ELIGIBLE for g in giveaways)
        active_items = [g for g in giveaways if g.status in (Status.ACTIVE, Status.UPCOMING) and not g.needs_review and g.bulgaria_eligibility != Eligibility.NOT_ELIGIBLE]
        review_items = [g for g in giveaways if g.needs_review and g.status != Status.EXPIRED and g.bulgaria_eligibility != Eligibility.NOT_ELIGIBLE]
        stats.external_active = sum(g.source_novelty == SourceNovelty.EXTERNAL for g in active_items)
        stats.known_active = sum(g.source_novelty == SourceNovelty.KNOWN for g in active_items)
        stats.social_candidates = sum(g.source_novelty == SourceNovelty.SOCIAL for g in giveaways)
        stats.external_review = sum(g.source_novelty in (SourceNovelty.EXTERNAL, SourceNovelty.SOCIAL) for g in review_items)
        stats.social_review = sum(g.source_novelty == SourceNovelty.SOCIAL for g in review_items)
        external_domains = {(urlsplit(g.original_url).hostname or "").lower().removeprefix("www.") for g in giveaways if g.source_novelty in (SourceNovelty.EXTERNAL, SourceNovelty.SOCIAL)}
        stats.unique_external_domains = len(external_domains - {"facebook.com", "m.facebook.com", "instagram.com"})
        discovered_domains = Counter((urlsplit(url).hostname or "").lower().removeprefix("www.") for url in seen if url.startswith("http"))
        for domain, count in discovered_domains.items():
            domain_items = [g for g in giveaways if (urlsplit(g.original_url).hostname or "").lower().removeprefix("www.") == domain]
            novelty = "KNOWN" if any(source_novelty(f"https://{domain}", settings.known_customer_domains) == SourceNovelty.KNOWN for _ in [0]) else "SOCIAL" if domain in {"facebook.com", "m.facebook.com", "instagram.com"} else "EXTERNAL"
            campaign_count = len(domain_items)
            fetched_count = domain_downloaded.get(domain, 0)
            stats.domain_contributions[domain] = {
                "discovered": count, "fetched": fetched_count, "campaigns": campaign_count,
                "active": sum(g in active_items for g in domain_items), "review": sum(g in review_items for g in domain_items),
                "expired": sum(g.status == Status.EXPIRED for g in domain_items),
                "not_eligible": sum(g.bulgaria_eligibility == Eligibility.NOT_ELIGIBLE for g in domain_items),
                "yield_per_100": round(campaign_count * 100 / fetched_count, 1) if fetched_count else 0.0,
                "novelty": novelty,
            }
        for result in all_results:
            if not result.query:
                continue
            entry = stats.query_performance.setdefault(result.query, {"type": result.query_type, "urls": 0, "campaigns": 0, "external": 0})
            entry["urls"] = int(entry["urls"]) + 1
        for item in giveaways:
            if item.found_from_query:
                entry = stats.query_performance.setdefault(item.found_from_query, {"type": item.found_from_query_type, "urls": 0, "campaigns": 0, "external": 0})
                entry["campaigns"] = int(entry["campaigns"]) + 1
                if item.source_novelty != SourceNovelty.KNOWN:
                    entry["external"] = int(entry["external"]) + 1
        stats.finished = datetime.now(SOFIA)
        report("6/6 Creating Excel", "Writing formatted workbook")
        name = ("demo_giveaways" if demo else "giveaways") + f"_{stats.finished:%Y-%m-%d_%H%M%S}.xlsx"
        output = export_workbook(root / "output" / name, giveaways, stats, stats.finished.date())
        report("Complete", f"Excel saved: {output}")
        return RunResult(giveaways, stats, output, cancelled())
    finally:
        cache.close()
