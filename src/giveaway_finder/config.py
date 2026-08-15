from __future__ import annotations

import json
from dataclasses import dataclass, fields
from pathlib import Path
from zoneinfo import ZoneInfo

from .paths import ensure_runtime_dirs

SOFIA = ZoneInfo("Europe/Sofia")
BG_MONTHS = ["януари", "февруари", "март", "април", "май", "юни", "юли", "август", "септември", "октомври", "ноември", "декември"]


@dataclass(slots=True)
class Settings:
    max_search_results_per_query: int = 20
    max_pages_per_run: int = 500
    max_pages_per_domain: int = 30
    max_crawl_depth: int = 1
    max_concurrency: int = 8
    per_domain_concurrency: int = 2
    request_timeout_seconds: int = 15
    request_delay_ms: int = 300
    max_response_bytes: int = 3_000_000
    cache_ttl_hours: int = 24
    likely_threshold: int = 55
    possible_threshold: int = 28
    search_providers: list[str] | None = None
    trusted_giveaway_domains: list[str] | None = None
    known_customer_domains: list[str] | None = None

    def __post_init__(self) -> None:
        if self.search_providers is None:
            self.search_providers = ["duckduckgo", "bing"]
        if self.trusted_giveaway_domains is None:
            self.trusted_giveaway_domains = ["spechelinagradi.com", "igraiteispechelete.com", "vsichkiigri.bg"]
        if self.known_customer_domains is None:
            self.known_customer_domains = []


@dataclass(frozen=True, slots=True)
class QuerySpec:
    text: str
    query_type: str = "general"


def _read_json(path: Path, default):
    try:
        with path.open("r", encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, json.JSONDecodeError):
        return default


def load_settings() -> Settings:
    root = ensure_runtime_dirs()
    raw = _read_json(root / "config" / "settings.json", {})
    allowed = {f.name for f in fields(Settings)}
    return Settings(**{k: v for k, v in raw.items() if k in allowed})


def load_query_specs(deep: bool = False, known_domains: list[str] | None = None) -> list[QuerySpec]:
    from datetime import datetime

    root = ensure_runtime_dirs()
    raw = _read_json(root / "config" / "queries.json", {"normal": [], "discovery": [], "social": [], "deep": []})
    now = datetime.now(SOFIA)
    context = {"month": BG_MONTHS[now.month - 1], "year": now.year, "next_year": now.year + 1}
    general = [QuerySpec(q, "general") for q in raw.get("normal", [])]
    exclusions = " ".join(f"-site:{domain.strip().lower().removeprefix('www.')}" for domain in (known_domains or []) if domain.strip())
    discovery = [QuerySpec(f"{q} {exclusions}".strip(), "external-discovery") for q in raw.get("discovery", [])]
    social = [QuerySpec(q, "social") for q in raw.get("social", [])]
    specs: list[QuerySpec] = []
    # Interleave high-value families so a provider's later rate limit cannot
    # consistently starve external or social discovery.
    while general or discovery or social:
        if general: specs.append(general.pop(0))
        if discovery: specs.append(discovery.pop(0))
        if social: specs.append(social.pop(0))
    if deep:
        specs.extend(QuerySpec(f"{q} {exclusions}".strip(), "external-discovery") for q in raw.get("deep", []))
    unique: dict[str, QuerySpec] = {}
    for spec in specs:
        text = spec.text.format(**context)
        unique.setdefault(text, QuerySpec(text, spec.query_type))
    return list(unique.values())


def load_queries(deep: bool = False) -> list[str]:
    return [spec.text for spec in load_query_specs(deep)]


def load_sources() -> list[dict]:
    root = ensure_runtime_dirs()
    return [s for s in _read_json(root / "config" / "sources.json", {"sources": []}).get("sources", []) if s.get("enabled", True)]
