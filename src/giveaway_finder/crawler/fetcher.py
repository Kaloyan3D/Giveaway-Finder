from __future__ import annotations

import asyncio
import logging
import time
import urllib.robotparser
from collections import defaultdict
from dataclasses import dataclass
from urllib.parse import urlsplit

import httpx

from ..config import Settings
from ..url_utils import canonicalize_url


@dataclass(slots=True)
class FetchResult:
    url: str
    final_url: str = ""
    html: str = ""
    status_code: int = 0
    error: str = ""
    content_type: str = ""


class EthicalFetcher:
    def __init__(self, settings: Settings):
        self.settings = settings
        self.global_sem = asyncio.Semaphore(settings.max_concurrency)
        self.domain_sems: dict[str, asyncio.Semaphore] = defaultdict(lambda: asyncio.Semaphore(settings.per_domain_concurrency))
        self.last_request: dict[str, float] = {}
        self.failures: dict[str, int] = defaultdict(int)
        self.robots: dict[str, urllib.robotparser.RobotFileParser | None] = {}
        self.robots_failures = 0
        self.user_agent = "BulgarianGiveawayFinder/1.0 (+manual desktop public-web discovery)"
        self.client = httpx.AsyncClient(headers={"User-Agent": self.user_agent, "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.2"}, follow_redirects=True, timeout=settings.request_timeout_seconds)

    async def __aenter__(self): return self
    async def __aexit__(self, *args): await self.client.aclose()

    async def _allowed(self, url: str) -> tuple[bool, str]:
        canonical = canonicalize_url(url)
        if not canonical:
            logging.warning("ROBOTS_SKIP_INVALID_URL page_url=%r", url)
            return False, "invalid_url"
        parts = urlsplit(canonical)
        origin = f"{parts.scheme}://{parts.netloc}"
        robots_url = f"{parts.scheme}://{parts.netloc}/robots.txt"
        if origin not in self.robots:
            parser = urllib.robotparser.RobotFileParser()
            try:
                response = await self.client.get(robots_url)
                if response.status_code == 200:
                    parser.parse(response.text.splitlines())
                    self.robots[origin] = parser
                else:
                    self.robots[origin] = None
            except Exception:
                self.robots_failures += 1
                logging.exception("ROBOTS_RETRIEVAL_FAILED origin=%r robots_url=%r page_url=%r", origin, robots_url, canonical)
                self.robots[origin] = None
        parser = self.robots[origin]
        try:
            return (True, "") if parser is None else (parser.can_fetch(self.user_agent, canonical), "")
        except Exception:
            self.robots_failures += 1
            logging.exception("ROBOTS_PARSE_FAILED origin=%r page_url=%r", origin, canonical)
            return True, ""

    async def fetch(self, url: str) -> FetchResult:
        canonical = canonicalize_url(url)
        if not canonical:
            logging.warning("FETCH_SKIP_INVALID_URL url=%r", url)
            return FetchResult(str(url), error="invalid_url")
        url = canonical
        host = (urlsplit(url).hostname or "").lower()
        if not host or self.failures[host] >= 4:
            return FetchResult(url, error="domain_suppressed")
        allowed, robots_error = await self._allowed(url)
        if robots_error:
            return FetchResult(url, error=robots_error)
        if not allowed:
            return FetchResult(url, error="robots_disallowed")
        async with self.global_sem, self.domain_sems[host]:
            delay = self.settings.request_delay_ms / 1000 - (time.monotonic() - self.last_request.get(host, 0))
            if delay > 0:
                await asyncio.sleep(delay)
            for attempt in range(3):
                try:
                    self.last_request[host] = time.monotonic()
                    async with self.client.stream("GET", url) as response:
                        content_type = response.headers.get("content-type", "")
                        if response.status_code in (401, 403, 404):
                            self.failures[host] += 1
                            return FetchResult(url, str(response.url), status_code=response.status_code, error=f"http_{response.status_code}", content_type=content_type)
                        if response.status_code in (429, 500, 502, 503, 504):
                            if attempt < 2:
                                await asyncio.sleep(0.7 * (2 ** attempt))
                                continue
                        response.raise_for_status()
                        if not any(t in content_type.lower() for t in ("html", "xml", "text")):
                            return FetchResult(url, str(response.url), status_code=response.status_code, error="unsupported_content", content_type=content_type)
                        data = bytearray()
                        async for chunk in response.aiter_bytes():
                            data.extend(chunk)
                            if len(data) > self.settings.max_response_bytes:
                                return FetchResult(url, str(response.url), status_code=response.status_code, error="response_too_large", content_type=content_type)
                        encoding = response.encoding or "utf-8"
                        return FetchResult(url, str(response.url), data.decode(encoding, errors="replace"), response.status_code, content_type=content_type)
                except (httpx.TimeoutException, httpx.NetworkError) as exc:
                    if attempt < 2:
                        await asyncio.sleep(0.7 * (2 ** attempt))
                        continue
                    self.failures[host] += 1
                    return FetchResult(url, error=type(exc).__name__)
                except httpx.HTTPError as exc:
                    self.failures[host] += 1
                    return FetchResult(url, error=type(exc).__name__)
        return FetchResult(url, error="retry_exhausted")
