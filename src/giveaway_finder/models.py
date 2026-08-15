from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import date, datetime
from enum import Enum
from typing import Any


class Status(str, Enum):
    ACTIVE = "ACTIVE"
    UPCOMING = "UPCOMING"
    EXPIRED = "EXPIRED"
    UNKNOWN = "UNKNOWN"


class Eligibility(str, Enum):
    ELIGIBLE = "ELIGIBLE"
    LIKELY = "LIKELY_ELIGIBLE"
    UNCERTAIN = "UNCERTAIN"
    NOT_ELIGIBLE = "NOT_ELIGIBLE"


class Classification(str, Enum):
    LIKELY = "LIKELY_GIVEAWAY"
    POSSIBLE = "POSSIBLE_GIVEAWAY"
    NOT = "NOT_GIVEAWAY"


class PageType(str, Enum):
    CAMPAIGN = "CAMPAIGN"
    CAMPAIGN_LISTING = "CAMPAIGN_LISTING"
    GIVEAWAY_TOOL = "GIVEAWAY_TOOL"
    GIVEAWAY_DIRECTORY = "GIVEAWAY_DIRECTORY"
    SERVICE_PAGE = "SERVICE_PAGE"
    PROMOTION_LISTING = "PROMOTION_LISTING"
    ARTICLE = "ARTICLE"
    POLICY = "POLICY"
    CATEGORY = "CATEGORY"
    OTHER = "OTHER"


class SourceNovelty(str, Enum):
    EXTERNAL = "EXTERNAL"
    SOCIAL = "SOCIAL"
    KNOWN = "KNOWN"


@dataclass(slots=True)
class SearchResult:
    url: str
    title: str = ""
    snippet: str = ""
    query: str = ""
    provider: str = ""
    query_type: str = "general"
    platform: str = ""
    discovered_at: datetime = field(default_factory=datetime.now)


@dataclass(slots=True)
class DateCandidate:
    parsed_date: date
    evidence: str
    source_region: str = "main"
    signal_type: str = "UNKNOWN"
    confidence_score: int = 0
    start: int = 0
    end: int = 0


@dataclass(slots=True)
class DateEvidence:
    start_date: date | None = None
    deadline: date | None = None
    draw_date: date | None = None
    winner_announcement_date: date | None = None
    confidence: int = 0
    conflicting: bool = False
    deadline_evidence: str = ""
    candidates: list[DateCandidate] = field(default_factory=list)


@dataclass(slots=True)
class Giveaway:
    title: str
    original_url: str
    organizer: str = ""
    prize: str = ""
    description: str = ""
    start_date: date | None = None
    deadline: date | None = None
    draw_date: date | None = None
    winner_announcement_date: date | None = None
    status: Status = Status.UNKNOWN
    bulgaria_eligibility: Eligibility = Eligibility.UNCERTAIN
    eligibility_reason: str = ""
    minimum_age: int | None = None
    purchase_required: bool | None = None
    minimum_purchase_bgn: float | None = None
    participation_requirements: str = ""
    requires_follow: bool = False
    requires_like: bool = False
    requires_comment: bool = False
    requires_share: bool = False
    requires_tag_friends: bool = False
    requires_registration: bool = False
    requires_receipt: bool = False
    requires_sms: bool = False
    requires_email: bool = False
    requires_subscription: bool = False
    source_name: str = ""
    source_type: str = "page"
    source_quality: str = "UNKNOWN"
    source_novelty: SourceNovelty = SourceNovelty.EXTERNAL
    platform: str = "Web"
    terms_url: str = ""
    other_sources: list[str] = field(default_factory=list)
    giveaway_score: int = 0
    relevance_score: int = 0
    confidence: str = "LOW"
    classification: Classification = Classification.NOT
    classification_reason: str = ""
    page_type: PageType = PageType.CAMPAIGN
    deadline_evidence: str = ""
    possible_duplicate: bool = False
    needs_review: bool = False
    review_reason: str = ""
    found_from_query: str = ""
    found_from_query_type: str = ""
    discovery_provider: str = ""
    discovered_at: datetime = field(default_factory=datetime.now)

    def as_dict(self) -> dict[str, Any]:
        result = asdict(self)
        for key, value in result.items():
            if isinstance(value, Enum):
                result[key] = value.value
        return result


@dataclass(slots=True)
class RunStats:
    started: datetime = field(default_factory=datetime.now)
    finished: datetime | None = None
    queries: int = 0
    search_results: int = 0
    unique_urls: int = 0
    pages_downloaded: int = 0
    pages_failed: int = 0
    potential_giveaways: int = 0
    active: int = 0
    review: int = 0
    expired: int = 0
    not_eligible: int = 0
    duplicates_removed: int = 0
    domains: set[str] = field(default_factory=set)
    failures: dict[str, int] = field(default_factory=dict)
    discovered_by_source: dict[str, int] = field(default_factory=dict)
    external_active: int = 0
    known_active: int = 0
    social_candidates: int = 0
    external_review: int = 0
    social_review: int = 0
    unique_external_domains: int = 0
    domain_contributions: dict[str, dict[str, int | float | str]] = field(default_factory=dict)
    query_performance: dict[str, dict[str, int | str]] = field(default_factory=dict)
    invalid_urls_skipped: int = 0
    robots_failures: int = 0
    giveaway_tools_rejected: int = 0
    giveaway_directories_rejected: int = 0
    low_yield_expansions_suppressed: int = 0
