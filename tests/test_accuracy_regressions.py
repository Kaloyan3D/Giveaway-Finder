from datetime import date

from giveaway_finder.analysis.analyzer import analyze_page
from giveaway_finder.analysis.dates import parse_dates
from giveaway_finder.analysis.page_type import classify_page_type
from giveaway_finder.analysis.rules import eligibility, extract_prize, extract_requirements
from giveaway_finder.crawler.source_parsers import extract_page
from giveaway_finder.dedup import deduplicate_giveaways
from giveaway_finder.models import Classification, Eligibility, Giveaway, PageType, Status
from giveaway_finder.discovery.feeds import is_relevant_crawl_url, parse_sitemap


def test_eldrive_deadline_beats_publication_measurement_and_related_dates():
    html = open("fixtures/eldrive_deadline_regression.html", encoding="utf-8").read()
    url = "https://www.spechelinagradi.com/2026/08/specheli-elektricheski-velosiped.html"
    page = extract_page(html, url)
    result = analyze_page(page.title, page.text, url, today=date(2026, 8, 13), regions=page.regions, trusted_domains=["spechelinagradi.com"])
    assert result.deadline == date(2026, 9, 6)
    assert result.status == Status.ACTIVE
    assert "Краен срок" in result.deadline_evidence
    assert result.winner_announcement_date == date(2026, 9, 18)
    assert result.purchase_required is None  # fixture does not claim a required purchase


def test_winner_announcement_is_not_deadline():
    evidence = parse_dates("Краен срок за участие: 20 август 2026. Победителят ще бъде обявен на 25 август 2026.", date(2026, 8, 13))
    assert evidence.deadline == date(2026, 8, 20)
    assert evidence.winner_announcement_date == date(2026, 8, 25)


def test_dash_date_range_uses_second_date_as_deadline_and_rolls_year():
    evidence = parse_dates("Период на играта: 16.12 – 10.01.2027 г.", date(2026, 8, 13))
    assert evidence.start_date == date(2026, 12, 16)
    assert evidence.deadline == date(2027, 1, 10)


def test_sports_fraction_is_not_a_date():
    evidence = parse_dates("Програма: 1/2-финали и финал на Световното", date(2026, 8, 13))
    assert evidence.deadline is None


def test_listing_page_is_not_campaign():
    html = "<main><h1>Игри</h1>" + "".join(f'<article><a href="/igra/{i}">Спечели награда {i}</a></article>' for i in range(10)) + "</main>"
    page_type, reason = classify_page_type("Игри", "Игри с награди", "https://portal.bg/igri", html)
    assert page_type == PageType.CAMPAIGN_LISTING
    result = analyze_page("Игри", "Игри с награди", "https://portal.bg/igri", page_type=page_type, page_type_reason=reason)
    assert result.classification == Classification.NOT


def test_discount_loyalty_page_is_not_giveaway():
    text = "Спестявай с XTRA партньорски отстъпки. Получи преференциална цена и купони от лоялната програма."
    page_type, _ = classify_page_type("XTRA партньорски отстъпки", text, "https://shop.bg/xtra", "")
    assert page_type == PageType.OTHER


def test_privacy_policy_is_rejected_but_remains_crawlable():
    page_type, reason = classify_page_type("Privacy Policy", "How we process data", "https://site.com/privacy-policy")
    assert page_type == PageType.POLICY
    assert reason == "junk_policy_or_utility_page"


def test_foreign_country_path_and_explicit_restriction_are_not_eligible():
    assert eligibility("Win a camera", "https://giveaways.com/country/canada/item")[0] == Eligibility.NOT_ELIGIBLE
    assert eligibility("Open only to residents of the United Kingdom.", "https://example.com/win")[0] == Eligibility.NOT_ELIGIBLE


def test_strong_win_title_on_trusted_source_is_likely():
    result = analyze_page("Спечелете 9 гейминг награди HATOR от Ozone", "Краен срок 30 август 2026. Играта е за жители на България.", "https://spechelinagradi.com/game", today=date(2026, 8, 13), trusted_domains=["spechelinagradi.com"])
    assert result.classification == Classification.LIKELY
    assert not result.needs_review


def test_cross_domain_duplicate_merges_sources():
    a = Giveaway("Спечелете волейболни топки Mikasa", "https://portal-a.bg/mikasa", organizer="Brand", prize="волейболни топки Mikasa", deadline=date(2026, 9, 1), giveaway_score=85)
    b = Giveaway("Спечели волейболни топки MIKASA!", "https://portal-b.com/win-mikasa", organizer="Brand", prize="топки MIKASA", deadline=date(2026, 9, 1), giveaway_score=75)
    result, removed = deduplicate_giveaways([a, b])
    assert removed == 1 and len(result) == 1
    assert result[0].other_sources == ["https://portal-b.com/win-mikasa"]


def test_http_https_mirror_is_not_retained_as_other_source():
    a = Giveaway("Спечелете 50 куфара", "https://portal.bg/game", deadline=date(2026, 9, 1))
    b = Giveaway("Спечелете 50 куфара", "http://portal.bg/game", deadline=date(2026, 9, 1))
    result, removed = deduplicate_giveaways([a, b])
    assert removed == 1 and result[0].other_sources == []


def test_prize_is_derived_from_strong_title():
    assert extract_prize("", "Спечели пътуване до Бали") == "пътуване до Бали"
    assert extract_prize("", "Спечелете 9 чисто нови 43-инчови телевизора") == "9 чисто нови 43-инчови телевизора"
    assert extract_prize("", "Спечелете 9 гейминг награди HATOR от Ozone") == "9 гейминг награди HATOR"


def test_contact_delivery_text_is_not_prize():
    text = "Наградата: три имена, телефон, имейл и адрес за доставка до офис на куриер."
    assert extract_prize(text, "Лятна игра") == ""


def test_bad_body_prize_falls_back_to_title():
    text = "Награда: резервни участници и спечелилия участник ще бъде уведомен."
    assert extract_prize(text, "Играй и спечели волейболни топки Mikasa") == "волейболни топки Mikasa"


def test_generic_giveaway_portal_homepage_is_listing_not_campaign():
    page_type, reason = classify_page_type("Спечели награди", "Краен срок 16 септември 2026. Спечелете часовници.", "https://spechelinagradi.com/")
    assert page_type == PageType.CAMPAIGN_LISTING
    assert reason == "generic_portal_homepage"


def test_generic_listing_titles_are_not_reviewable_campaigns():
    for title in ("Игри с награди", "Актуални игри с награди и промоции"):
        html = "<main>" + "".join(f'<article><a href="/igra/{i}">Игра {i}</a></article>' for i in range(9)) + "</main>"
        assert classify_page_type(title, "Разгледайте всички кампании", "https://portal.bg/promotions", html)[0] in (PageType.CAMPAIGN_LISTING, PageType.GIVEAWAY_DIRECTORY)


def test_historical_gastronomic_guide_is_article_not_active_campaign():
    text = "Гастрономически пътеводител 2025. От 20 октомври до 20 ноември. Как да участваш в играта? Регистрирай се за томболата."
    page_type, reason = classify_page_type("Гастрономически пътеводител", text, "https://metro.bg/igri/gastronomicheski-patevoditel")
    assert page_type == PageType.ARTICLE
    assert reason == "historical_campaign_or_article"


def test_editorial_win_and_award_articles_are_rejected():
    examples = (
        ("Компанията спечели отличието за най-добра марка", "Новини за индустриалните награди."),
        ("Колко би спечелила всяка страна от олимпийското си злато?", "Инфографика и анализ."),
        ("Game of Gold или златото в настолните игри. Инфографика", "Редакционна статия."),
    )
    for title, text in examples:
        assert classify_page_type(title, text, "https://example.bg/article/story")[0] == PageType.ARTICLE


def test_keyword_only_page_without_entry_intent_is_article():
    page_type, reason = classify_page_type("История на голяма награда", "Статия за награда, игра и победители от миналото.", "https://example.bg/story")
    assert page_type == PageType.ARTICLE
    assert reason == "keyword_only_without_participation_intent"


def test_giveaway_background_asset_page_is_article():
    assert classify_page_type("Giveaway Background Vector Images", "Free download prize template", "https://assets.example/vector")[0] == PageType.SERVICE_PAGE
    assert classify_page_type("Free Instagram Comment Picker and Giveaways Tool", "Pick a winner", "https://utility.example/tool")[0] == PageType.GIVEAWAY_TOOL
    assert classify_page_type("GiveawayBase - Every day new giveaway!", "Latest giveaways", "https://giveawaybase.com/")[0] == PageType.CAMPAIGN_LISTING


def test_purchase_amount_requires_strong_context_and_rejects_exchange_rate_tail():
    bad = "Получаваш точки: 1 € / 1.95583 лв. от стойността на покупката. Код 95583."
    assert extract_requirements(bad).minimum_purchase_bgn is None
    assert extract_requirements("Направи покупка за минимум 30 лв. и регистрирай касовата бележка.").minimum_purchase_bgn == 30
    assert extract_requirements("Минимална стойност 25 EUR за участие.").minimum_purchase_bgn == 25


def test_prize_stops_before_participation_instruction_and_url():
    text = "Награда: ваучер за почивка в Португалия. Всеки участник трябва да влезе на https://example.bg и да се регистрира."
    assert extract_prize(text) == "ваучер за почивка в Португалия"
    contaminated = "Награда: iPhone 17 изисква се регистрация на минимум 19 уникални промоционални кодове"
    assert extract_prize(contaminated) == "iPhone 17"
    assert extract_prize("Награда: почивка на Малдивите, всеки участник трябва да се регистрира") == "почивка на Малдивите"


def test_irrelevant_urls_are_filtered_before_enqueue():
    rejected = ("https://x.bg/login", "https://x.bg/privacy-policy", "https://x.bg/tag/games", "https://x.bg/page/12", "https://x.bg/cart", "https://x.bg/image.jpg")
    assert all(not is_relevant_crawl_url(url, "giveaway награда") for url in rejected)
    assert is_relevant_crawl_url("https://x.bg/igra/specheli-telefon", "Участвай")
    xml = "<urlset>" + "".join(f"<url><loc>{url}</loc></url>" for url in rejected) + "<url><loc>https://x.bg/igra/specheli</loc></url></urlset>"
    assert parse_sitemap(xml, "https://x.bg/sitemap.xml")[0] == ["https://x.bg/igra/specheli"]


def test_sitemap_filter_does_not_trust_keyword_in_hostname_or_old_archives():
    assert not is_relevant_crawl_url("https://spechelinagradi.com/ordinary-post")
    assert not is_relevant_crawl_url("https://spechelinagradi.com/2022/03/specheli-telefon.html")
    assert not is_relevant_crawl_url("https://spechelinagradi.com/2025/12/specheli-telefon.html")
    assert is_relevant_crawl_url("https://spechelinagradi.com/2026/08/specheli-telefon.html")
