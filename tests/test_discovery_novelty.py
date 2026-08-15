from datetime import date

from giveaway_finder.config import QuerySpec, Settings, load_query_specs
from giveaway_finder.dedup import deduplicate_giveaways
from giveaway_finder.discovery.social import (
    is_likely_social_campaign_url,
    social_platform,
    source_novelty,
    strong_search_giveaway,
)
from giveaway_finder.discovery.search import decode_bing_url
from giveaway_finder.models import Giveaway, SearchResult, SourceNovelty, Status
from giveaway_finder.orchestration.runner import build_snippet_review_candidate


def test_known_and_external_domain_classification():
    known = ["customer.bg"]
    assert source_novelty("https://www.customer.bg/game", known) == SourceNovelty.KNOWN
    assert source_novelty("https://brand.bg/promo", known) == SourceNovelty.EXTERNAL


def test_social_url_detection_and_generic_homepages_rejected():
    assert social_platform("https://www.facebook.com/brand/posts/123") == "Facebook"
    assert social_platform("https://m.facebook.com/brand/photos/456") == "Facebook"
    assert social_platform("https://www.instagram.com/p/ABC123/") == "Instagram"
    assert is_likely_social_campaign_url("https://facebook.com/brand/posts/123")
    assert is_likely_social_campaign_url("https://facebook.com/permalink.php?story_fbid=123&id=456")
    assert is_likely_social_campaign_url("https://instagram.com/reel/ABC123")
    assert not is_likely_social_campaign_url("https://facebook.com/")
    assert not is_likely_social_campaign_url("https://facebook.com/groups/1465015340423542")
    assert not is_likely_social_campaign_url("https://instagram.com/login")


def test_strong_social_snippet_preserved_and_weak_rejected():
    strong = "GIVEAWAY! Спечели iPhone. Последвай профила, харесай и отбележи приятел."
    assert strong_search_giveaway("Instagram Giveaway", strong, social=True)
    assert not strong_search_giveaway("Brand profile", "Нова награда за нашия дизайн.", social=True)
    assert not strong_search_giveaway("Giveaway Background Vector Images", "Free download prize template")


def test_bing_redirect_decodes_to_original_result_url():
    encoded = "https://www.bing.com/ck/a?u=a1aHR0cHM6Ly93d3cuaW5zdGFncmFtLmNvbS9wL0FCQzEyMy8&ntb=1"
    assert decode_bing_url(encoded) == "https://www.instagram.com/p/ABC123/"


def test_inaccessible_social_without_deadline_becomes_review_not_active():
    settings = Settings(known_customer_domains=["customer.bg"])
    result = SearchResult("https://instagram.com/p/ABC123", "Instagram Giveaway", "Спечели ваучер. Последвай ни и отбележи приятел.", "site:instagram.com giveaway България", "duckduckgo", "social", "Instagram")
    item = build_snippet_review_candidate(result, result.url, settings, inaccessible=True)
    assert item is not None
    assert item.source_novelty == SourceNovelty.SOCIAL
    assert item.platform == "Instagram"
    assert item.deadline is None
    assert item.needs_review
    assert item.status not in (Status.ACTIVE, Status.UPCOMING)
    assert "Inaccessible social page" in item.review_reason
    assert item.found_from_query_type == "social"


def test_generic_or_weak_social_result_is_not_retained():
    settings = Settings()
    generic = SearchResult("https://instagram.com/", "Instagram", "Игра и награда", provider="duckduckgo", query_type="social")
    weak = SearchResult("https://facebook.com/brand/posts/123", "Brand news", "Получихме престижна награда.", provider="duckduckgo", query_type="social")
    assert build_snippet_review_candidate(generic, generic.url, settings, inaccessible=True) is None
    assert build_snippet_review_candidate(weak, weak.url, settings, inaccessible=True) is None


def test_foreign_indexed_result_without_bulgaria_signal_is_rejected():
    settings = Settings()
    result = SearchResult("https://brand.com/giveaway", "Nationwide Giveaway", "Celebrating the United States with prizes for American customers.", provider="bing")
    assert build_snippet_review_candidate(result, result.url, settings, inaccessible=True) is None


def test_discovery_queries_exclude_configured_known_domain():
    specs = load_query_specs(False, ["customer.bg"])
    discovery = [spec for spec in specs if spec.query_type == "external-discovery"]
    general = [spec for spec in specs if spec.query_type == "general"]
    assert discovery and all("-site:customer.bg" in spec.text for spec in discovery)
    assert general and all("-site:customer.bg" not in spec.text for spec in general)
    assert any(spec.query_type == "social" for spec in specs)


def test_mixed_known_external_merge_prefers_external_and_retains_known_source():
    known = Giveaway("Спечели електрически велосипед Sprint", "https://customer.bg/game", deadline=date(2026, 9, 1), giveaway_score=95, source_quality="TRUSTED_PORTAL", source_novelty=SourceNovelty.KNOWN)
    external = Giveaway("Спечели електрически велосипед Sprint", "https://brand.bg/promo", deadline=date(2026, 9, 1), giveaway_score=80, source_quality="OFFICIAL", source_novelty=SourceNovelty.EXTERNAL)
    merged, removed = deduplicate_giveaways([known, external])
    assert removed == 1
    assert merged[0].original_url == "https://brand.bg/promo"
    assert merged[0].source_novelty == SourceNovelty.EXTERNAL
    assert "https://customer.bg/game" in merged[0].other_sources
