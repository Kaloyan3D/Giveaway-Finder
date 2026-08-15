import asyncio
from pathlib import Path
from uuid import uuid4

from openpyxl import load_workbook

from giveaway_finder.config import Settings
from giveaway_finder.crawler.fetcher import FetchResult
from giveaway_finder.orchestration import runner


def test_invalid_middle_candidate_is_skipped_and_later_pages_export(monkeypatch):
    runtime = Path(".test_artifacts") / f"runner-{uuid4().hex}"
    for name in ("config", "data", "logs", "output"):
        (runtime / name).mkdir(parents=True, exist_ok=True)

    sources = [
        {"url": f"https://site-{index}.example.bg/promo", "name": str(index), "type": "page"}
        for index in range(203)
    ]
    sources.insert(101, {"url": "/robots.txt", "name": "Malformed", "type": "page"})
    fetched = []

    class FakeFetcher:
        robots_failures = 0

        def __init__(self, settings):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return None

        async def fetch(self, url):
            fetched.append(url)
            html = "<html><title>Information</title><main>No campaign here.</main></html>"
            return FetchResult(url=url, final_url=url, html=html, status_code=200, content_type="text/html")

    async def no_search(*args, **kwargs):
        return [], {}

    monkeypatch.setattr(runner, "ensure_runtime_dirs", lambda: runtime)
    monkeypatch.setattr(runner, "load_settings", lambda: Settings(max_concurrency=20, max_pages_per_run=300))
    monkeypatch.setattr(runner, "load_query_specs", lambda *args, **kwargs: [])
    monkeypatch.setattr(runner, "discover_search", no_search)
    monkeypatch.setattr(runner, "load_sources", lambda: sources)
    monkeypatch.setattr(runner, "EthicalFetcher", FakeFetcher)

    result = asyncio.run(runner.run_search(force_fresh=True))

    assert result.stats.invalid_urls_skipped == 1
    assert fetched[:203] == [f"https://site-{index}.example.bg/promo" for index in range(203)]
    assert all(url.startswith(("http://", "https://")) for url in fetched)
    assert "/robots.txt" not in fetched
    assert result.output_path.exists()
    workbook = load_workbook(result.output_path, read_only=True)
    assert "Run Summary" in workbook.sheetnames
