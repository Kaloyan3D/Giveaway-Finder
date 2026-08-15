from datetime import date

from giveaway_finder.dedup import deduplicate_giveaways, normalize_url
from giveaway_finder.models import Giveaway


def test_url_normalization_removes_tracking():
    assert normalize_url("HTTPS://Example.BG/promo/?utm_source=x&item=4#rules") == "https://example.bg/promo?item=4"


def test_campaign_fuzzy_deduplication():
    first = Giveaway("Лятна игра с големи награди", "https://brand.bg/promo", organizer="Brand", deadline=date(2026, 8, 31), giveaway_score=90)
    second = Giveaway("Лятна игра с големи награди!", "https://brand.bg/promo/?utm_source=facebook", organizer="Brand", deadline=date(2026, 8, 31), giveaway_score=80)
    result, removed = deduplicate_giveaways([first, second])
    assert len(result) == 1
    assert removed == 1


def test_different_campaigns_are_kept():
    a = Giveaway("Лятна игра", "https://brand.bg/summer", organizer="Brand", deadline=date(2026, 8, 31))
    b = Giveaway("Коледна игра", "https://brand.bg/christmas", organizer="Brand", deadline=date(2026, 12, 31))
    result, removed = deduplicate_giveaways([a, b])
    assert len(result) == 2 and removed == 0

