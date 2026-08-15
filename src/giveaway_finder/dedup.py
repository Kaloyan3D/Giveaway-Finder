from __future__ import annotations

import logging
import re
import unicodedata
from urllib.parse import urlsplit, urlunsplit

from rapidfuzz.fuzz import ratio, token_set_ratio

from .models import Giveaway, SourceNovelty
from .url_utils import canonicalize_url

GENERIC_PREFIX = re.compile(r"^(?:спечели(?: си)?|спечелете(?: си)?|играй и спечели|участвай и спечели|участвайте и спечелете|купи и спечели|подаряваме|раздаваме)\s+", re.I)
STOP = {"награда", "награди", "игра", "томбола", "giveaway", "конкурс", "с", "и", "за", "от", "the", "a"}
SOURCE_PRIORITY = {"OFFICIAL_RULES": 6, "OFFICIAL": 5, "OFFICIAL_SOCIAL": 4, "TRUSTED_PORTAL": 3, "AGGREGATOR": 2, "SECONDARY": 1, "SEARCH_RESULT": 0, "UNKNOWN": 0}
NOVELTY_PRIORITY = {SourceNovelty.EXTERNAL: 3, SourceNovelty.SOCIAL: 2, SourceNovelty.KNOWN: 1}


def normalize_url(url: str) -> str:
    return canonicalize_url(url) or ""


def _url_identity(url: str) -> str:
    normalized_url = normalize_url(url)
    if not normalized_url:
        return ""
    normalized = urlsplit(normalized_url)
    return urlunsplit(("", normalized.netloc, normalized.path, normalized.query, ""))


def deduplicate_urls(urls: list[str]) -> list[str]:
    return list(dict.fromkeys(normalize_url(url) for url in urls if url.startswith(("http://", "https://"))))


def normalize_campaign_text(text: str, remove_prefix: bool = False) -> str:
    text = unicodedata.normalize("NFKC", text).lower()
    if remove_prefix:
        text = GENERIC_PREFIX.sub("", text)
    words = re.findall(r"[a-zа-я0-9]+", text, re.I)
    return " ".join(word for word in words if word not in STOP)


def _duplicate_score(a: Giveaway, b: Giveaway) -> tuple[bool, int]:
    if _url_identity(a.original_url) == _url_identity(b.original_url):
        return True, 100
    at, bt = normalize_campaign_text(a.title, True), normalize_campaign_text(b.title, True)
    if not at or not bt:
        return False, 0
    title_score = max(ratio(at, bt), token_set_ratio(at, bt))
    same_deadline = bool(a.deadline and b.deadline and a.deadline == b.deadline)
    if title_score >= 97:
        return True, int(title_score)
    if same_deadline and title_score >= 80:
        return True, int(title_score)
    organizer_score = ratio(normalize_campaign_text(a.organizer), normalize_campaign_text(b.organizer)) if a.organizer and b.organizer else 0
    prize_score = token_set_ratio(normalize_campaign_text(a.prize), normalize_campaign_text(b.prize)) if a.prize and b.prize else 0
    if same_deadline and organizer_score >= 70 and prize_score >= 75:
        return True, int((organizer_score + prize_score) / 2)
    return False, int(title_score)


def _richness(item: Giveaway) -> int:
    return item.giveaway_score + 8 * sum(bool(v) for v in (item.prize, item.organizer, item.deadline_evidence, item.participation_requirements, item.terms_url)) + SOURCE_PRIORITY.get(item.source_quality, 0) * 12 + NOVELTY_PRIORITY.get(item.source_novelty, 0) * 8


def _merge(primary: Giveaway, other: Giveaway) -> Giveaway:
    primary_rank = _richness(primary) + SOURCE_PRIORITY.get(primary.source_quality, 0) * 10 + NOVELTY_PRIORITY.get(primary.source_novelty, 0) * 4
    other_rank = _richness(other) + SOURCE_PRIORITY.get(other.source_quality, 0) * 10 + NOVELTY_PRIORITY.get(other.source_novelty, 0) * 4
    if other_rank > primary_rank:
        primary, other = other, primary
    urls = [*primary.other_sources, other.original_url, *other.other_sources]
    primary.other_sources = [url for url in dict.fromkeys(urls) if _url_identity(url) != _url_identity(primary.original_url)]
    if not primary.prize or len(other.prize) > len(primary.prize): primary.prize = other.prize
    if not primary.organizer or primary.organizer in ("duckduckgo", "bing", "internal_link"): primary.organizer = other.organizer
    if not primary.deadline or (other.deadline and other.confidence == "HIGH" and primary.confidence != "HIGH"):
        primary.deadline, primary.deadline_evidence = other.deadline, other.deadline_evidence
    if not primary.participation_requirements: primary.participation_requirements = other.participation_requirements
    if primary.purchase_required is False or other.purchase_required is False:
        primary.purchase_required = False
    elif primary.purchase_required is None:
        primary.purchase_required = other.purchase_required
    if primary.minimum_purchase_bgn is None: primary.minimum_purchase_bgn = other.minimum_purchase_bgn
    if not primary.terms_url: primary.terms_url = other.terms_url
    if primary.source_novelty != SourceNovelty.EXTERNAL and other.source_novelty == SourceNovelty.EXTERNAL:
        primary.source_novelty = SourceNovelty.EXTERNAL
    elif primary.source_novelty == SourceNovelty.KNOWN and other.source_novelty == SourceNovelty.SOCIAL:
        primary.source_novelty = SourceNovelty.SOCIAL
    platforms = [p for p in (primary.platform, other.platform) if p]
    primary.platform = ", ".join(dict.fromkeys(platforms)) or "Web"
    queries = [q for q in (primary.found_from_query, other.found_from_query) if q]
    primary.found_from_query = " | ".join(dict.fromkeys(queries))
    query_types = [q for q in (primary.found_from_query_type, other.found_from_query_type) if q]
    primary.found_from_query_type = ", ".join(dict.fromkeys(query_types))
    primary.giveaway_score = max(primary.giveaway_score, other.giveaway_score)
    primary.relevance_score = max(primary.relevance_score, other.relevance_score)
    return primary


def deduplicate_giveaways(items: list[Giveaway]) -> tuple[list[Giveaway], int]:
    kept: list[Giveaway] = []
    removed = 0
    for item in sorted(items, key=_richness, reverse=True):
        match_index = None
        similarity = 0
        for index, existing in enumerate(kept):
            duplicate, score = _duplicate_score(item, existing)
            if duplicate:
                match_index, similarity = index, score
                break
        if match_index is not None:
            removed += 1
            matched_url = kept[match_index].original_url
            kept[match_index] = _merge(kept[match_index], item)
            logging.info("DUPLICATE matched_to=%s similarity=%s url=%s", matched_url, similarity, item.original_url)
        else:
            kept.append(item)
    return kept, removed
