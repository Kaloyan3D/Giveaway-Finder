"""Run the production pipeline with smaller validation-only page/result ceilings."""
from __future__ import annotations

import argparse
import asyncio
import sys

import giveaway_finder.orchestration.runner as runner
from giveaway_finder.config import load_settings as production_settings


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser()
    parser.add_argument("--max-pages", type=int, default=240)
    parser.add_argument("--max-results", type=int, default=10)
    parser.add_argument("--force-fresh", action="store_true")
    parser.add_argument("--deep", action="store_true")
    parser.add_argument("--query-type", choices=("general", "external-discovery", "social"))
    args = parser.parse_args()
    original = runner.load_settings
    original_queries = runner.load_query_specs

    def bounded_settings():
        settings = production_settings()
        settings.max_pages_per_run = min(settings.max_pages_per_run, args.max_pages)
        settings.max_pages_per_domain = min(settings.max_pages_per_domain, 20)
        settings.max_search_results_per_query = min(settings.max_search_results_per_query, args.max_results)
        return settings

    runner.load_settings = bounded_settings
    if args.query_type:
        runner.load_query_specs = lambda deep, known: [spec for spec in original_queries(deep, known) if spec.query_type == args.query_type]
    try:
        result = asyncio.run(runner.run_search(deep=args.deep, force_fresh=args.force_fresh, progress=lambda phase, message, counters: print(f"[{phase}] {message}")))
    finally:
        runner.load_settings = original
        runner.load_query_specs = original_queries
    stats = result.stats
    print(
        f"OUTPUT={result.output_path}\nSEARCH_RESULTS={stats.search_results}\nURLS={stats.unique_urls}\n"
        f"PAGES_DOWNLOADED={stats.pages_downloaded}\nPAGES_FAILED={stats.pages_failed}\n"
        f"POTENTIAL={stats.potential_giveaways}\nACTIVE={stats.active}\nEXTERNAL_ACTIVE={stats.external_active}\n"
        f"KNOWN_ACTIVE={stats.known_active}\nREVIEW={stats.review}\nEXTERNAL_REVIEW={stats.external_review}\n"
        f"SOCIAL={stats.social_candidates}\nUNIQUE_EXTERNAL_DOMAINS={stats.unique_external_domains}\n"
        f"DUPLICATES={stats.duplicates_removed}\nINVALID_URLS_SKIPPED={stats.invalid_urls_skipped}\n"
        f"ROBOTS_FAILURES={stats.robots_failures}"
    )


if __name__ == "__main__":
    main()
