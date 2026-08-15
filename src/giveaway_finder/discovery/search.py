from __future__ import annotations

import asyncio
import base64
from abc import ABC, abstractmethod
from urllib.parse import parse_qs, quote_plus, unquote, urlparse

import httpx
from bs4 import BeautifulSoup

from ..config import QuerySpec
from ..models import SearchResult
from .social import social_platform


class SearchProvider(ABC):
    name = "base"

    @abstractmethod
    async def search(self, client: httpx.AsyncClient, query: str, max_results: int, query_type: str = "general") -> list[SearchResult]: ...


class DuckDuckGoProvider(SearchProvider):
    name = "duckduckgo"

    async def search(self, client: httpx.AsyncClient, query: str, max_results: int, query_type: str = "general") -> list[SearchResult]:
        results: list[SearchResult] = []
        offset = 0
        while len(results) < max_results and offset <= 30:
            response = await client.get("https://html.duckduckgo.com/html/", params={"q": query, "s": offset})
            response.raise_for_status()
            soup = BeautifulSoup(response.text, "html.parser")
            page_count = 0
            for link in soup.select("a.result__a"):
                href = link.get("href", "")
                if "uddg=" in href:
                    href = unquote(parse_qs(urlparse(href).query).get("uddg", [href])[0])
                container = link.find_parent(class_="result")
                snippet_node = container.select_one(".result__snippet") if container else None
                if href.startswith("http"):
                    results.append(SearchResult(href, link.get_text(" ", strip=True), snippet_node.get_text(" ", strip=True) if snippet_node else "", query, self.name, query_type, social_platform(href)))
                    page_count += 1
                if len(results) >= max_results:
                    break
            if page_count == 0 or max_results <= 30:
                break
            offset += 30
        return results


class BingProvider(SearchProvider):
    name = "bing"

    async def search(self, client: httpx.AsyncClient, query: str, max_results: int, query_type: str = "general") -> list[SearchResult]:
        response = await client.get("https://www.bing.com/search", params={"q": query, "count": min(max_results, 50), "setlang": "bg"})
        response.raise_for_status()
        soup = BeautifulSoup(response.text, "html.parser")
        results: list[SearchResult] = []
        for item in soup.select("li.b_algo"):
            link = item.select_one("h2 a")
            snippet = item.select_one(".b_caption p")
            if link and str(link.get("href", "")).startswith("http"):
                href = decode_bing_url(str(link["href"]))
                results.append(SearchResult(href, link.get_text(" ", strip=True), snippet.get_text(" ", strip=True) if snippet else "", query, self.name, query_type, social_platform(href)))
            if len(results) >= max_results:
                break
        return results


PROVIDERS = {p.name: p for p in (DuckDuckGoProvider(), BingProvider())}


def decode_bing_url(url: str) -> str:
    """Decode Bing's public result redirect without following it."""
    parsed = urlparse(url)
    if not parsed.netloc.lower().endswith("bing.com"):
        return url
    encoded = parse_qs(parsed.query).get("u", [""])[0]
    if not encoded.startswith("a1"):
        return url
    try:
        payload = encoded[2:] + "=" * (-len(encoded[2:]) % 4)
        decoded = base64.urlsafe_b64decode(payload).decode("utf-8")
        return decoded if decoded.startswith(("http://", "https://")) else url
    except (ValueError, UnicodeDecodeError):
        return url


async def discover_search(queries: list[str | QuerySpec], enabled: list[str], max_results: int, log=lambda msg: None, cancelled=lambda: False) -> tuple[list[SearchResult], dict[str, int]]:
    headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 BulgarianGiveawayFinder/1.0"}
    results: list[SearchResult] = []
    failures: dict[str, int] = {}
    async with httpx.AsyncClient(headers=headers, follow_redirects=True, timeout=20) as client:
        for index, query_spec in enumerate(queries, 1):
            if cancelled():
                break
            query = query_spec.text if isinstance(query_spec, QuerySpec) else query_spec
            query_type = query_spec.query_type if isinstance(query_spec, QuerySpec) else "general"
            log(f'Searching {index}/{len(queries)}: "{query}"')
            query_results: list[SearchResult] = []
            for name in enabled:
                provider = PROVIDERS.get(name)
                if not provider:
                    continue
                try:
                    query_results = await provider.search(client, query, max_results, query_type)
                    if query_results:
                        log(f"{provider.name}: found {len(query_results)} results")
                        break
                except (httpx.HTTPError, ValueError) as exc:
                    key = f"search_{provider.name}_{type(exc).__name__}"
                    failures[key] = failures.get(key, 0) + 1
                    log(f"{provider.name} unavailable; trying fallback")
            results.extend(query_results)
            await asyncio.sleep(0.4)
    return results, failures
