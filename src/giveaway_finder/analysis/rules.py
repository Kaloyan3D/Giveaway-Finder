from __future__ import annotations

import re
from dataclasses import dataclass, field
from urllib.parse import unquote, urlsplit

from ..models import Classification, Eligibility


POSITIVE = {
    "игра с награди": 30, "игри с награди": 30, "участвай и спечели": 30,
    "участвайте и спечелете": 30, "купи и спечели": 28, "томбола": 25,
    "промоционална игра": 28, "giveaway": 28, "sweepstakes": 28,
    "влез в играта": 22, "играй за": 18,
    "спечели": 15, "спечелете": 15, "награда": 8, "награди": 8,
    "официални правила": 16, "условия за участие": 18, "регистрирай": 12,
    "теглене": 10, "конкурс с награди": 18, "подаряваме": 15, "раздаваме": 15,
}
NEGATIVE = {
    "играта приключи": -50, "приключила игра": -50, "кампанията приключи": -45,
    "победителите бяха": -25, "победителят беше": -25, "вече получиха": -30,
    "award ceremony": -30, "награда за принос": -25, "спортен турнир": -25,
    "casino": -35, "казино": -35, "залози": -30,
    "евровизия": -40,
    "програма на световното": -45, "по дати и часове": -25,
}

STRONG_TITLE = re.compile(r"^(?:спечели(?: си)?|спечелете(?: си)?|участвай и спечели|участвайте и спечелете|играй и спечели|подаряваме|раздаваме|купи и спечели)\b", re.I)
DISCOUNT_TERMS = re.compile(r"(?:отстъпк|намалени|партньорски отстъпки|преференциална цена|спест(?:и|явай)|купон|cashback|лоялна програма)", re.I)


def relevance(text: str, has_future_date: bool, likely_threshold: int = 55, possible_threshold: int = 28, *, title: str = "", url: str = "", trusted_domains: list[str] | None = None) -> tuple[int, Classification, list[str]]:
    lower = " ".join(text.lower().split())
    score = 0
    reasons: list[str] = []
    for phrase, weight in POSITIVE.items():
        if phrase in lower:
            score += weight
            reasons.append(phrase)
    for phrase, weight in NEGATIVE.items():
        if phrase in lower:
            score += weight
            reasons.append(phrase)
    if has_future_date:
        score += 14
    if STRONG_TITLE.search(title.strip()):
        score += 35
        reasons.append("strong giveaway title")
    host = (urlsplit(url).hostname or "").removeprefix("www.")
    if trusted_domains and any(host == domain or host.endswith("." + domain) for domain in trusted_domains) and (STRONG_TITLE.search(title.strip()) or score >= 20):
        score += 18
        reasons.append("trusted giveaway source")
    if re.search(r"(?:участвай|участвайте|enter|register|регистрирай).{0,100}(?:спечели|награда|prize)", lower):
        score += 15
    discount_hits = len(DISCOUNT_TERMS.findall(lower[:10000]))
    if discount_hits >= 2 and not re.search(r"(?:шанс да спечел|томбола|теглене|prize draw|купи и спечели)", lower):
        score -= 55
        reasons.append("discount/loyalty page")
    score = max(0, min(100, score))
    classification = Classification.LIKELY if score >= likely_threshold else Classification.POSSIBLE if score >= possible_threshold else Classification.NOT
    return score, classification, reasons


COUNTRIES = {
    "bulgaria": ("bulgaria", "българия"),
    "united_states": ("united states", "usa", "u.s.a.", "u.s.", "us"),
    "united_kingdom": ("united kingdom", "uk", "u.k.", "britain"),
    "canada": ("canada",), "germany": ("germany", "deutschland"), "france": ("france",),
    "italy": ("italy", "italia"), "spain": ("spain", "españa"), "romania": ("romania",),
    "greece": ("greece",), "netherlands": ("netherlands",), "poland": ("poland",), "australia": ("australia",),
}
FOREIGN_NAMES = tuple(alias for country, aliases in COUNTRIES.items() if country != "bulgaria" for alias in aliases)
FOREIGN_PATTERN = "|".join(sorted(map(re.escape, FOREIGN_NAMES), key=len, reverse=True))
FOREIGN_ONLY = re.compile(rf"(?:(?:open|available|valid)\s+only\s+to\s+(?:legal\s+)?residents?\s+of\s+(?:the\s+)?(?:{FOREIGN_PATTERN})|(?:{FOREIGN_PATTERN})\s+residents?\s+only|(?:country|valid only in|open only in)\s*:?\s*(?:{FOREIGN_PATTERN})|shipping only (?:within|to) (?!bulgaria))", re.I)
EXPLICIT_BG = (
    "територията на република българия", "територията на българия", "жители на българия",
    "живеещи в българия", "адрес в българия", "български участници", "residents of bulgaria",
    "open to bulgaria", "eligible in bulgaria",
)


def eligibility(text: str, url: str) -> tuple[Eligibility, int, str]:
    lower = text.lower()
    path_title = unquote(urlsplit(url).path).lower().replace("-", " ").replace("_", " ")
    country_path = re.search(r"/country/([^/]+)", path_title)
    if country_path and "bulgaria" not in country_path.group(1):
        foreign = next((name for name in FOREIGN_NAMES if name in country_path.group(1)), country_path.group(1))
        return Eligibility.NOT_ELIGIBLE, 0, f"Country path is explicitly limited to {foreign}."
    if FOREIGN_ONLY.search(lower):
        return Eligibility.NOT_ELIGIBLE, 0, "Explicitly restricted to another country."
    if any(p in lower for p in EXPLICIT_BG):
        return Eligibility.ELIGIBLE, 100, "Explicitly states that participants in Bulgaria are eligible."
    score = 0
    host = (urlsplit(url).hostname or "").lower()
    if host.endswith(".bg"):
        score += 25
    if len(re.findall(r"[а-яА-Я]", text)) > 80:
        score += 20
    if re.search(r"\b(?:лв\.?|лева|bgn)\b", lower):
        score += 12
    if "българия" in lower:
        score += 18
    if score >= 45:
        return Eligibility.LIKELY, score, "Bulgarian-language/source signals found; territorial eligibility is not explicit."
    return Eligibility.UNCERTAIN, score, "No explicit Bulgarian territorial eligibility was found."


@dataclass(slots=True)
class Requirements:
    summary: str = ""
    flags: dict[str, bool] = field(default_factory=dict)
    purchase_required: bool | None = None
    minimum_purchase_bgn: float | None = None
    minimum_age: int | None = None


REQ_PATTERNS = {
    "requires_follow": (r"\bпоследвай(?:те)?\b", r"\bfollow\b"),
    "requires_like": (r"\bхаресай(?:те)?\b", r"\blike (?:the |this )?(?:post|page)"),
    "requires_comment": (r"\bкоментирай(?:те)?\b", r"\bcomment\b"),
    "requires_share": (r"\bсподели(?:те)?\b", r"\bshare\b"),
    "requires_tag_friends": (r"(?:отбележ(?:и|ете)|тагни|тагнете|tag).{0,30}(?:приятел|friend)",),
    "requires_registration": (r"\bрегистрирай(?:те)?(?: се)?\b", r"\bregister\b"),
    "requires_receipt": (r"касов(?:а|ата)?(?:\s+си)?\s+бележка|касов бон|receipt",),
    "requires_sms": (r"\bsms\b",),
    "requires_email": (r"(?:e-?mail|имейл|електронна поща)",),
    "requires_subscription": (r"\bабонирай(?:те)? се\b|\bsubscribe\b",),
}
LABELS = {
    "requires_follow": "Follow page", "requires_like": "Like post", "requires_comment": "Comment",
    "requires_share": "Share", "requires_tag_friends": "Tag friends", "requires_registration": "Register",
    "requires_receipt": "Register receipt", "requires_sms": "Send SMS", "requires_email": "Provide email",
    "requires_subscription": "Subscribe",
}


def extract_requirements(text: str) -> Requirements:
    lower = text.lower()
    flags = {key: any(re.search(p, lower, re.I) for p in patterns) for key, patterns in REQ_PATTERNS.items()}
    purchase_positive = bool(re.search(r"\b(?:закупи|закупете|покупка|при покупка|купи|purchase)\b|касова бележка|касов бон", lower))
    purchase_negative = bool(re.search(r"(?:не се изисква(?:т)?|без задължителна|no)\s+(?:покупка|purchase)", lower))
    purchase = False if purchase_negative else True if purchase_positive else None
    amount = None
    amount_patterns = (
        r"(?:минимум|минимална стойност|покупка\s+(?:за|на|над)|за минимум)\s*(?:от\s*)?(?<![\d.,])(\d{1,5}(?:[.,]\d{1,2})?)\s*(?:лв\.?|лева|bgn|€|eur)\b",
        r"(?<![\d.,])(\d{1,5}(?:[.,]\d{1,2})?)\s*(?:лв\.?|лева|bgn|€|eur)\b.{0,30}(?:минимум|минимална стойност|покупка\s+(?:за|на|над))",
    )
    for pattern in amount_patterns:
        match = re.search(pattern, lower)
        if match:
            parsed = float(match.group(1).replace(",", "."))
            # Entry thresholds must be plausible amounts and occur in explicit minimum/purchase-value context.
            if 0 < parsed <= 100_000:
                amount = parsed
            break
    age = None
    age_match = re.search(r"(?:18\+|(?:над|навършили|на възраст над|aged?)\s*(1[3-9]|2[0-5])\s*(?:години|years?)?)", lower)
    if age_match:
        age = 18 if "18+" in age_match.group(0) else int(age_match.group(1))
    summary = "; ".join(label for key, label in LABELS.items() if flags[key])
    if purchase:
        summary = "; ".join(filter(None, (summary, "Purchase required")))
    return Requirements(summary, flags, purchase, amount, age)


BAD_PRIZE = re.compile(r"(?:три имена|адрес за доставка|офис на куриер|телефон(?: за контакт|\s*:)|имейл(?: адрес|\s*:)|получаване на наград|доставка(?:та)? на наград|срок за получаване|лични данни|speedy|econt|регистрираш|регистрацията|регистрационен номер|резервни участници|спечелилия участник|ще бъде изтеглен)", re.I)
TITLE_PRIZE_PREFIX = re.compile(r"^(?:спечели(?: си)?|спечелете(?: си)?|играй и спечели|участвай и спечели|участвайте и спечелете|подаряваме|раздаваме|купи и спечели|виж тук и спечели\s*[-:]?)\s+", re.I)


def _clean_prize(candidate: str) -> str:
    candidate = " ".join(candidate.strip(" •-:.;|\t").split())
    instruction_boundary = re.compile(r"\s+(?=(?:за участие|(?:всеки\s+)?участник(?:ът)? трябва|участниците трябва|трябва да|изисква се|необходимо е|регистрирай(?:те)?|влезте на|посетете|купи(?:те)?|закупи(?:те)?|регистрирай(?:те)?.{0,25}(?:касова бележка|бон)|https?://|www\.))", re.I)
    candidate = instruction_boundary.split(candidate, maxsplit=1)[0]
    candidate = re.split(r"(?:\s+[—|]\s+|\s+от\s+(?:Ozone|Лидл|Lidl|Kaufland)\b)", candidate, maxsplit=1, flags=re.I)[0]
    candidate = candidate.rstrip(" ,:;.-–—")
    if len(candidate) < 3 or len(candidate) > 180 or BAD_PRIZE.search(candidate):
        return ""
    return candidate


def extract_prize(text: str, title: str = "", structured_prize: str = "") -> str:
    if (clean := _clean_prize(structured_prize)):
        return clean
    explicit = re.compile(r"(?:^|\n)\s*(?:награда(?:та)?|наградите|голямата награда|prize(?:s)?)\s*(?:е|са|:|-)\s*([^\n]{3,220})", re.I)
    match = explicit.search(text)
    if match and (clean := _clean_prize(re.split(r"[.;]", match.group(1), maxsplit=1)[0])):
        return clean
    sentence_patterns = (
        r"(?:може да спечелите|ще спечели|ще получи|за награда)\s+([^\n.!?]{3,180})",
        r"предоставят? се (?:следните )?награди?\s*(?::|-)\s*([^\n.!?]{3,180})",
    )
    for pattern in sentence_patterns:
        match = re.search(pattern, text, re.I)
        if match and (clean := _clean_prize(match.group(1))):
            return clean
    title_clean = re.sub(r"\s+[-|]\s+(?:ИГРАЙТЕ И СПЕЧЕЛЕТЕ|Спечели награди|VsichkiIgri\.bg).*$", "", title, flags=re.I)
    if TITLE_PRIZE_PREFIX.search(title_clean):
        return _clean_prize(TITLE_PRIZE_PREFIX.sub("", title_clean))
    return ""
