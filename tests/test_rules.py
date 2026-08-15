from datetime import date

from giveaway_finder.analysis.analyzer import analyze_page
from giveaway_finder.analysis.rules import eligibility, extract_requirements, relevance
from giveaway_finder.models import Classification, Eligibility, Status


ACTIVE = """Участвайте в нашата лятна игра с награди.
Играта се провежда от 1 август 2026 г. до 31 август 2026 г.
Право на участие имат лица над 18 години с постоянен адрес на територията на Република България.
Последвайте страницата. Харесайте публикацията. Отбележете двама приятели.
Награда: iPhone. Не се изисква покупка.
Победителят ще бъде обявен на 2 септември 2026 г."""


def test_active_fixture_analysis():
    result = analyze_page("Лятна игра", ACTIVE, "https://example.bg/promo", today=date(2026, 8, 13))
    assert result.classification == Classification.LIKELY
    assert result.deadline == date(2026, 8, 31)
    assert result.winner_announcement_date == date(2026, 9, 2)
    assert result.bulgaria_eligibility == Eligibility.ELIGIBLE
    assert result.purchase_required is False
    assert result.minimum_age == 18
    assert result.requires_follow and result.requires_like and result.requires_tag_friends
    assert result.prize == "iPhone"


def test_foreign_only_rejected():
    status, score, reason = eligibility("Giveaway open to US residents only.", "https://example.com")
    assert status == Eligibility.NOT_ELIGIBLE
    assert score == 0
    assert "another country" in reason


def test_weak_bg_domain_is_not_proof():
    status, _, _ = eligibility("A short page", "https://example.bg")
    assert status == Eligibility.UNCERTAIN


def test_purchase_amount_and_receipt():
    result = extract_requirements("Закупи продукти за минимум 30 лв. и регистрирай касовата си бележка.")
    assert result.purchase_required is True
    assert result.minimum_purchase_bgn == 30
    assert result.flags["requires_receipt"]
    assert result.flags["requires_registration"]


def test_historical_relevance_penalty():
    score, classification, _ = relevance("Играта приключи. Победителите бяха обявени и вече получиха наградите.", False)
    assert classification == Classification.NOT
    assert score < 28


def test_purchase_campaign_is_giveaway():
    text = "Закупи продукти за минимум 30 лв. и регистрирай касовата си бележка до 25 август 2026 г., за да участваш за една от 10 награди."
    result = analyze_page("Купи и спечели", text, "https://promo.bg/game", today=date(2026, 8, 13))
    assert result.classification == Classification.LIKELY
    assert result.deadline == date(2026, 8, 25)
    assert result.minimum_purchase_bgn == 30

