from datetime import date

import pytest

from giveaway_finder.analysis.analyzer import analyze_page
from giveaway_finder.analysis.dates import parse_dates
from giveaway_finder.analysis.page_type import classify_page_type
from giveaway_finder.config import Settings
from giveaway_finder.discovery.efficiency import domain_expansion_budget, search_result_expansion_worthy
from giveaway_finder.discovery.feeds import is_relevant_crawl_url
from giveaway_finder.models import PageType, SearchResult, Status
from giveaway_finder.orchestration.runner import build_snippet_review_candidate


@pytest.mark.parametrize("title", [
    "Instagram Giveaway App",
    "Facebook Comment Picker",
    "YouTube Giveaway Comment Picker",
    "Random Winner Picker",
    "Create a Giveaway",
    "Contest Management Software",
])
def test_giveaway_infrastructure_is_not_a_campaign(title):
    page_type, _ = classify_page_type(title, "Create and manage contests. Pick winners from comments.", "https://platform.example/tools/comment-picker")
    assert page_type == PageType.GIVEAWAY_TOOL


def test_giveaway_templates_and_vectors_are_service_pages():
    page_type, _ = classify_page_type("Free Giveaway Background Vectors", "Download giveaway templates", "https://assets.example/vector/giveaway")
    assert page_type == PageType.SERVICE_PAGE


def test_upcoming_giveaways_is_a_directory_but_hosted_campaign_survives():
    directory_html = "<main><h1>Upcoming Giveaways</h1>" + "".join(f'<article><a href="/campaign/{i}">Campaign {i}</a></article>' for i in range(8)) + "</main>"
    assert classify_page_type("Upcoming Giveaways", "Campaign A Campaign B Campaign C Campaign D", "https://app-sorteos.com/en/upcoming-giveaways", directory_html)[0] == PageType.GIVEAWAY_DIRECTORY
    hosted = "Win an iPhone 17. Enter before 31 August 2026. Follow Brand X and submit the form."
    assert classify_page_type("Brand Summer Giveaway", hosted, "https://gleam.io/ABC123/brand-summer-giveaway")[0] == PageType.CAMPAIGN
    assert classify_page_type("\u041a\u043e\u043d\u043a\u0443\u0440\u0441\u0438", "\u0420\u0430\u0437\u0433\u043b\u0435\u0434\u0430\u0439\u0442\u0435 \u0432\u0441\u0438\u0447\u043a\u0438", "https://konkurs-bg.com/")[0] == PageType.GIVEAWAY_DIRECTORY


@pytest.mark.parametrize("text,start,deadline", [
    ("\u0423\u0447\u0430\u0441\u0442\u0432\u0430\u0439 \u0432 \u043d\u0430\u0448\u0430\u0442\u0430 \u0438\u0433\u0440\u0430 \u0432 \u043f\u0435\u0440\u0438\u043e\u0434\u0430 23-30.03.2026 \u0433.", date(2026, 3, 23), date(2026, 3, 30)),
    ("\u0412 \u043f\u0435\u0440\u0438\u043e\u0434\u0430 23.03-30.03.2026", date(2026, 3, 23), date(2026, 3, 30)),
    ("\u0412 \u043f\u0435\u0440\u0438\u043e\u0434\u0430 23.03.2026 - 30.03.2026", date(2026, 3, 23), date(2026, 3, 30)),
    ("\u043e\u0442 23 \u0434\u043e 30 \u043c\u0430\u0440\u0442 2026", date(2026, 3, 23), date(2026, 3, 30)),
    ("\u043e\u0442 23.03 \u0434\u043e 30.03.2026", date(2026, 3, 23), date(2026, 3, 30)),
])
def test_social_date_ranges(text, start, deadline):
    result = parse_dates(text, date(2026, 8, 14))
    assert result.start_date == start
    assert result.deadline == deadline


def test_inaccessible_social_expired_and_active_snippet_dates():
    settings = Settings()
    expired = SearchResult(
        "https://facebook.com/brand/posts/123", "GIVEAWAY",
        "\u0423\u0447\u0430\u0441\u0442\u0432\u0430\u0439 \u0432 \u043d\u0430\u0448\u0430\u0442\u0430 \u0438\u0433\u0440\u0430 \u0432 \u043f\u0435\u0440\u0438\u043e\u0434\u0430 23-30.03.2026 \u0433. \u0421\u043f\u0435\u0447\u0435\u043b\u0438 \u043d\u0430\u0433\u0440\u0430\u0434\u0430.",
        provider="duckduckgo", query_type="social", platform="Facebook",
    )
    item = build_snippet_review_candidate(expired, expired.url, settings, inaccessible=True)
    assert item and item.deadline == date(2026, 3, 30) and item.status == Status.EXPIRED
    assert item.deadline_evidence and item.source_quality == "SEARCH_SNIPPET"

    active = analyze_page("GIVEAWAY", "", "https://facebook.com/brand/posts/456", snippet="\u0418\u0433\u0440\u0430\u0442\u0430 \u043f\u0440\u043e\u0434\u044a\u043b\u0436\u0430\u0432\u0430 \u0434\u043e 30.08.2026 \u0433.", today=date(2026, 8, 14))
    assert active.deadline == date(2026, 8, 30)
    assert active.needs_review


def test_winner_and_post_dates_are_not_deadlines():
    winner = parse_dates("\u041f\u043e\u0431\u0435\u0434\u0438\u0442\u0435\u043b\u044f\u0442 \u0449\u0435 \u0431\u044a\u0434\u0435 \u043e\u0431\u044f\u0432\u0435\u043d \u043d\u0430 30.08.2026.", date(2026, 8, 14))
    assert winner.winner_announcement_date == date(2026, 8, 30)
    assert winner.deadline is None
    posted = parse_dates("Posted 13 August 2026", date(2026, 8, 14))
    assert posted.deadline is None


def test_low_yield_domain_budget_does_not_block_direct_campaign():
    assert domain_expansion_budget(500, 0, 30) == 3
    direct = SearchResult("https://example.com/summer-giveaway", "Brand Summer Giveaway", "Win an iPhone. Enter before 31 August 2026.")
    assert search_result_expansion_worthy(direct)


def test_generic_game_and_asset_paths_are_filtered_but_campaign_combinations_survive():
    assert not is_relevant_crawl_url("https://poki.com/en/games/play/subway-surfers", "Free browser game")
    assert not is_relevant_crawl_url("https://assets.example/stock-photo/giveaway-background", "background vector")
    assert is_relevant_crawl_url("https://brand.bg/games/summer-giveaway", "Win a prize")
    assert not is_relevant_crawl_url("https://brand.bg/wp-json/oembed/1.0/embed?url=https://brand.bg/giveaway", "giveaway")
