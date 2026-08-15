from __future__ import annotations

import re
from urllib.parse import unquote, urlsplit

from bs4 import BeautifulSoup

from ..models import PageType
from .dates import find_dates

JUNK_PATH = re.compile(r"/(?:privacy(?:-policy)?|terms(?:-of-use)?|contact|about(?:-us)?|login|register|signup|faq|help|cookies?(?:-policy)?|author|winners?|postal-entry|live/archive|uspeshna-registratsia)(?:/|$)", re.I)
CATEGORY_PATH = re.compile(r"/(?:category|categories|tag|country|page)(?:/|$)", re.I)
JUNK_TITLES = re.compile(r"^(?:privacy policy|terms of use|contact|about us|faq|login|register|thank you|all categories|cookie policy|winners?|печеливши|победители|успешна регистрация|политика за поверителност|условия за ползване|контакти|за нас|често задавани въпроси|вход|регистрация|благодарим|всички категории)\s*(?:[-|].*)?$", re.I)
GENERIC_LISTING = re.compile(r"^(?:игри|игри с награди|всички игри|промоции|оферти(?: и промоции)?|giveaways|contests|promotions|all giveaways)\s*(?:[-|].*)?$", re.I)
DISCOUNT = re.compile(r"(?:отстъпк|намалени|партньорски отстъпки|преференциална цена|спест(?:и|явай)|купон|cashback|лоялна програма)", re.I)
WIN_CONTEXT = re.compile(r"(?:спечел|награда|томбола|теглене|giveaway|prize draw|chance to win)", re.I)
ARTICLE_TITLE = re.compile(r"(?:спечели (?:отличието|наградата за)|колко би спечелил|колко би спечелила|инфографика|awards?\b|програма на световното|по дати и часове|новини|giveaway\s+(?:background|vector|template)|free\s+download.*giveaway|comment\s+picker)", re.I)
ENTRY_INTENT = re.compile(r"(?:участвай|участвайте|как да участва|за участие|участникът|регистрирай|регистрирайте|купи и спечели|закупи.{0,60}спечел|касов(?:а)? (?:бележка|бон)|официални правила|условия за участие|теглене|томбола|краен срок|срок за участие|шанс да спечел|може да спечел|giveaway|enter (?:the|this)|how to enter|official rules|prize draw)", re.I)
STRONG_IMPERATIVE_TITLE = re.compile(r"^(?:спечели(?: си)?|спечелете(?: си)?|участвай|участвайте|играй и спечели|купи и спечели|подаряваме|раздаваме)\b", re.I)


GIVEAWAY_TOOL_INTENT = re.compile(
    r"(?:comment (?:picker|generator)|winner picker|random (?:winner )?picker|giveaway (?:app|generator|software|tool)|"
    r"contest (?:app|management software|platform)|create (?:a )?giveaway|manage contests?|social media contest tool|"
    r"raffle generator|lead campaigns?|marketing agencies|email marketing tool|\bpicker tool\b|"
    r"\u0438\u0437\u0431\u043e\u0440 \u043d\u0430 \u043f\u043e\u0431\u0435\u0434\u0438\u0442\u0435\u043b|\u0433\u0435\u043d\u0435\u0440\u0430\u0442\u043e\u0440 \u0437\u0430 \u0442\u043e\u043c\u0431\u043e\u043b\u0430|\u0441\u044a\u0437\u0434\u0430\u0439 (?:\u0438\u0433\u0440\u0430|\u0442\u043e\u043c\u0431\u043e\u043b\u0430))",
    re.I,
)
GIVEAWAY_DIRECTORY_INTENT = re.compile(
    r"(?:upcoming giveaways|giveaway directory|all giveaways|latest giveaways|browse giveaways|explore\s*&\s*win|"
    r"hundreds of giveaways|largest .*giveaway directory|\u0430\u043a\u0442\u0443\u0430\u043b\u043d\u0438 \u0438\u0433\u0440\u0438|\u0432\u0441\u0438\u0447\u043a\u0438 \u0438\u0433\u0440\u0438)",
    re.I,
)
GIVEAWAY_ASSET_SERVICE = re.compile(r"(?:giveaway templates?|giveaway background|free giveaway .*vectors?|stock (?:photo|vector).{0,30}giveaway)", re.I)
MULTI_PLATFORM_TOOL = re.compile(r"(?:instagram.{0,100}facebook.{0,100}(?:tiktok|youtube|twitter)|facebook.{0,100}instagram.{0,100}(?:tiktok|youtube|twitter))", re.I)
GENERIC_BG_DIRECTORY_TITLE = re.compile(r"^(?:\u043a\u043e\u043d\u043a\u0443\u0440\u0441\u0438|\u0438\u0433\u0440\u0438 \u0441 \u043d\u0430\u0433\u0440\u0430\u0434\u0438|\u0430\u043a\u0442\u0443\u0430\u043b\u043d\u0438 \u0438\u0433\u0440\u0438)\s*(?:[-|].*)?$", re.I)


def classify_page_type(title: str, text: str, url: str, html: str = "") -> tuple[PageType, str]:
    path = unquote(urlsplit(url).path).lower().rstrip("/")
    clean_title = " ".join(title.split()).strip()
    if JUNK_PATH.search(path) or "/wp-json/" in path or JUNK_TITLES.match(clean_title):
        return PageType.POLICY, "junk_policy_or_utility_page"
    normalized_path = re.sub(r"[-_/]+", " ", path)
    intent_text = f"{clean_title}\n{text[:4000]}\n{normalized_path}"
    if GENERIC_BG_DIRECTORY_TITLE.match(clean_title) or GIVEAWAY_DIRECTORY_INTENT.search(clean_title) or GIVEAWAY_DIRECTORY_INTENT.search(path):
        return PageType.GIVEAWAY_DIRECTORY, "giveaway_directory_intent"
    if GIVEAWAY_ASSET_SERVICE.search(intent_text):
        return PageType.SERVICE_PAGE, "giveaway_asset_or_template_service"
    if GIVEAWAY_TOOL_INTENT.search(intent_text) or MULTI_PLATFORM_TOOL.search(clean_title):
        return PageType.GIVEAWAY_TOOL, "giveaway_creation_or_picker_tool"
    if path in ("", "/") and (GENERIC_LISTING.match(clean_title) or clean_title.lower() in ("спечели награди", "играй и спечели", "giveaway") or re.search(r"(?:giveawaybase|giveaway directory|every day new giveaway)", clean_title, re.I)):
        return PageType.CAMPAIGN_LISTING, "generic_portal_homepage"
    if re.search(r"(?:sitemap|/feed(?:/|$)|/feeds/)", f"{path}?{urlsplit(url).query}", re.I):
        return PageType.CATEGORY, "feed_or_sitemap_document"
    if CATEGORY_PATH.search(path):
        return PageType.CATEGORY, "category_or_country_listing_path"
    if path in ("/igri", "/games", "/giveaways", "/promotions", "/promo", "/oferti"):
        return PageType.CAMPAIGN_LISTING, "generic_campaign_listing_path"
    current_year = __import__("datetime").date.today().year
    leading = f"{clean_title}\n{text[:500]}"
    years = [int(year) for year in re.findall(r"\b20\d{2}\b", leading)]
    if years and max(years) < current_year and not any(year >= current_year for year in years):
        return PageType.ARTICLE, "historical_campaign_or_article"
    if ARTICLE_TITLE.search(clean_title):
        return PageType.ARTICLE, "editorial_or_award_article"
    dates = find_dates(text)
    links = 0
    card_count = 0
    if html:
        soup = BeautifulSoup(html, "html.parser")
        links = len({a.get("href") for a in soup.find_all("a", href=True) if re.search(r"(?:игр|promo|giveaway|contest|specheli|nagrad)", f"{a.get_text(' ', strip=True)} {a.get('href')}", re.I)})
        card_count = len(soup.select("article, .card, [class*='grid-item'], [class*='promo-card'], [class*='campaign-card']"))
    strong_campaign_title = bool(STRONG_IMPERATIVE_TITLE.match(clean_title))
    campaign_slug = bool(re.search(r"/(?:20\d{2}/\d{1,2}/|igra/|game/|games/go/|igri/[^/]+$)", path, re.I))
    if GENERIC_LISTING.match(clean_title) or ((links >= 8 or card_count >= 8 or (len(dates) >= 5 and links >= 4)) and not strong_campaign_title and not campaign_slug):
        return PageType.CAMPAIGN_LISTING, "multiple_campaign_listing_signals"
    discount_hits = len(DISCOUNT.findall(f"{title}\n{text[:8000]}"))
    win_hits = len(WIN_CONTEXT.findall(f"{title}\n{text[:8000]}"))
    if discount_hits >= 2 and win_hits < 2:
        return PageType.OTHER, "discount_or_loyalty_page"
    campaign_intent = bool(ENTRY_INTENT.search(f"{title}\n{text[:12000]}")) or strong_campaign_title
    if re.search(r"(?:новини|news|article|блог)", path) and not campaign_intent:
        return PageType.ARTICLE, "article_without_campaign_evidence"
    if win_hits and not campaign_intent:
        return PageType.ARTICLE, "keyword_only_without_participation_intent"
    return PageType.CAMPAIGN, "campaign_candidate"
