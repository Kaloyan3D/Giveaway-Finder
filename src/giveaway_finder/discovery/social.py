from __future__ import annotations

import re
from urllib.parse import urlsplit

from ..models import SourceNovelty


SOCIAL_HOSTS = {
    "facebook.com": "Facebook",
    "m.facebook.com": "Facebook",
    "instagram.com": "Instagram",
}
FACEBOOK_POST = re.compile(r"/(?:posts|photos|reel|videos|share)/(?:[^/?#]+)", re.I)
FACEBOOK_QUERY_POST = re.compile(r"^/(?:permalink|story|photo)\.php$", re.I)
INSTAGRAM_POST = re.compile(r"/(?:p|reel|reels|tv)/[^/?#]+", re.I)
GENERIC_SOCIAL_PATH = re.compile(r"^/(?:|login|accounts|explore|home|about|privacy|legal)/?$", re.I)
GENERIC_FACEBOOK_GROUP = re.compile(r"^/groups/[^/]+/?$", re.I)

STRONG_GIVEAWAY = re.compile(r"\b(?:giveaway|томбола|подаряваме|раздаваме|спечели(?:те)?|участвай(?:те)?\s+и\s+спечели(?:те)?|игра\s+с\s+награди)\b", re.I)
ACTION_SIGNAL = re.compile(r"\b(?:участвай(?:те)?|отбележи(?:те)?\s+приятел|тагни(?:ете)?|харесай(?:те)?|последвай(?:те)?|коментирай(?:те)?|follow|like|comment|tag)\b", re.I)
PRIZE_SIGNAL = re.compile(r"\b(?:награда|награди|подарък|ваучер|телефон|iphone|почивка|екскурзия|билети|козметика|лева|bgn)\b", re.I)
SEARCH_JUNK = re.compile(r"(?:giveaway\s+(?:background|template|vector|software)|background\s+(?:image|photo|vector)|free\s+download|wallpaper|comment\s+picker|уикипедия|wikipedia)", re.I)


def social_platform(url: str) -> str:
    host = (urlsplit(url).hostname or "").lower().removeprefix("www.")
    return SOCIAL_HOSTS.get(host, "")


def is_social_url(url: str) -> bool:
    return bool(social_platform(url))


def is_likely_social_campaign_url(url: str) -> bool:
    platform = social_platform(url)
    path = urlsplit(url).path or "/"
    if not platform or GENERIC_SOCIAL_PATH.match(path):
        return False
    if platform == "Instagram":
        return bool(INSTAGRAM_POST.search(path))
    if GENERIC_FACEBOOK_GROUP.match(path):
        return False
    if FACEBOOK_POST.search(path) or (FACEBOOK_QUERY_POST.match(path) and bool(urlsplit(url).query)):
        return True
    # Facebook commonly indexes page-scoped posts with changing URL shapes.
    return len([part for part in path.split("/") if part]) >= 2


def strong_search_giveaway(title: str, snippet: str, *, social: bool = False) -> bool:
    text = f"{title}\n{snippet}".strip()
    if SEARCH_JUNK.search(text):
        return False
    strong = len(STRONG_GIVEAWAY.findall(text))
    complementary = bool(ACTION_SIGNAL.search(text)) + bool(PRIZE_SIGNAL.search(text))
    if social:
        return strong >= 1 and complementary >= 1
    return strong >= 1 and (complementary >= 1 or strong >= 2)


def source_novelty(url: str, known_domains: list[str] | None = None) -> SourceNovelty:
    if is_social_url(url):
        return SourceNovelty.SOCIAL
    host = (urlsplit(url).hostname or "").lower().removeprefix("www.")
    if any(host == domain.lower().removeprefix("www.") or host.endswith("." + domain.lower().removeprefix("www.")) for domain in (known_domains or [])):
        return SourceNovelty.KNOWN
    return SourceNovelty.EXTERNAL
