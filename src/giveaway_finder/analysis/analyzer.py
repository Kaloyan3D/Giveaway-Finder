from __future__ import annotations

import re
from datetime import date
from urllib.parse import urlsplit

from ..models import Classification, Eligibility, Giveaway, PageType, Status
from .dates import campaign_status, parse_dates
from .rules import eligibility, extract_prize, extract_requirements, relevance


def analyze_page(title: str, text: str, url: str, *, snippet: str = "", query: str = "", source_name: str = "", source_type: str = "page", source_quality: str = "UNKNOWN", today: date | None = None, likely_threshold: int = 55, possible_threshold: int = 28, page_type: PageType = PageType.CAMPAIGN, page_type_reason: str = "", regions: list[tuple[str, str]] | None = None, trusted_domains: list[str] | None = None, structured_prize: str = "") -> Giveaway:
    combined = "\n".join(filter(None, (title, snippet, text)))
    date_regions = [("heading", title)] + (regions or [("main", "\n".join(filter(None, (snippet, text))))])
    dates = parse_dates(combined, today, date_regions)
    status = campaign_status(dates.start_date, dates.deadline, today, dates.confidence)
    rel_score, classification, classification_reasons = relevance(combined, bool(dates.deadline and dates.deadline >= (today or date.today())), likely_threshold, possible_threshold, title=title, url=url, trusted_domains=trusted_domains)
    if page_type != PageType.CAMPAIGN:
        classification = Classification.NOT
        classification_reasons.append(page_type_reason or f"non-campaign page type {page_type.value}")
    eligible, eligibility_score, reason = eligibility(combined, url)
    host = (urlsplit(url).hostname or "").removeprefix("www.")
    trusted = bool(trusted_domains and any(host == domain or host.endswith("." + domain) for domain in trusted_domains))
    if eligible.value == "UNCERTAIN" and trusted and dates.deadline and dates.deadline >= (today or date.today()) and re.match(r"^(?:спечели|спечелете|участвай|участвайте|играй|подаряваме|раздаваме|купи и спечели)\b", title.strip(), re.I):
        eligible, eligibility_score, reason = Eligibility.LIKELY, 48, "Trusted Bulgarian giveaway source, strong campaign title, and a future deadline; no foreign-only restriction found."
    requirements = extract_requirements(combined)
    organizer_match = re.search(r"(?:организатор(?:и)?(?: на играта)? (?:е|са)|organized by)\s*[:–-]?\s*([^\n.;]{2,100})", combined, re.I)
    organizer = organizer_match.group(1).strip(" „”\"") if organizer_match else source_name or (urlsplit(url).hostname or "").removeprefix("www.")
    review_reasons: list[str] = []
    if classification != Classification.NOT and not dates.deadline:
        review_reasons.append("deadline unknown")
    if classification != Classification.NOT and eligible.value == "UNCERTAIN":
        review_reasons.append("Bulgaria eligibility unclear")
    if classification.value == "POSSIBLE_GIVEAWAY":
        review_reasons.append("weak giveaway relevance")
    if dates.conflicting:
        review_reasons.append("conflicting dates")
    confidence_points = rel_score + min(20, dates.confidence // 5) + min(20, eligibility_score // 5)
    confidence = "HIGH" if confidence_points >= 95 else "MEDIUM" if confidence_points >= 60 else "LOW"
    prize = extract_prize(combined, title, structured_prize)
    completeness = sum(bool(v) for v in (title, dates.deadline, organizer, requirements.summary, prize))
    quality_score = max(0, min(100, int(rel_score * .45 + eligibility_score * .25 + dates.confidence * .15 + completeness * 3)))
    giveaway = Giveaway(
        title=title.strip() or "Untitled giveaway", original_url=url, organizer=organizer,
        prize=prize, description=(snippet or text[:400]).strip(), start_date=dates.start_date,
        deadline=dates.deadline, draw_date=dates.draw_date, winner_announcement_date=dates.winner_announcement_date,
        status=status, bulgaria_eligibility=eligible, eligibility_reason=reason,
        minimum_age=requirements.minimum_age, purchase_required=requirements.purchase_required,
        minimum_purchase_bgn=requirements.minimum_purchase_bgn, participation_requirements=requirements.summary,
        source_name=source_name or organizer, source_type=source_type, source_quality=source_quality,
        giveaway_score=quality_score, relevance_score=rel_score, confidence=confidence,
        classification=classification, classification_reason="; ".join(classification_reasons), page_type=page_type,
        deadline_evidence=dates.deadline_evidence, needs_review=bool(review_reasons), review_reason="; ".join(review_reasons),
        found_from_query=query,
    )
    for key, value in requirements.flags.items():
        setattr(giveaway, key, value)
    return giveaway
