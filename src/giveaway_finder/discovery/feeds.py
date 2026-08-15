from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from datetime import date
from urllib.parse import unquote, urlsplit

import httpx
from bs4 import BeautifulSoup

from ..models import SearchResult
from ..url_utils import canonicalize_url

URL_WORDS = re.compile(r"(?:promo|promotion|giveaway|game|contest|campaign|igra|igri|nagrada|specheli|tombol|konkurs|наград|игр|спечели)", re.I)
SKIP_URL = re.compile(r"/(?:account|my-account|login|logout|signup|register|privacy(?:-policy)?|contacts?|about(?:-us)?|authors?|tags?|archives?|search|cart|checkout|wishlist|cookies?(?:-policy)?|faq|help|wp-json|page/\d+)(?:/|$)|\.(?:jpg|jpeg|png|gif|webp|svg|css|js|woff2?|ttf|ico|mp4|zip)(?:\?|$)", re.I)
PATH_RELEVANCE = re.compile(r"(?:^|[/_.-])(?:promo(?:tion|cii?|ция|ции)?|giveaways?|contests?|campaigns?|games?|igra|igri|nagrada|nagradi|specheli|tombol[ai]?|konkurs[ai]?|наград[аи]?|игр[аи]?|спечели)(?:[/_.-]|$)", re.I)
DATED_ARCHIVE = re.compile(r"/(20\d{2})/(?:0?[1-9]|1[0-2])(?:/|$)")
LOW_VALUE_DISCOVERY = re.compile(r"(?:/(?:free-?)?games?/(?:play/)?|wallpapers?|vectors?|templates?|stock[-_/ ]?photo|downloads?|/docs?/|/forums?/|/support/|/login/|/account/|/authors?/|/tags?/|/archives?/|/page/\d+)", re.I)
CAMPAIGN_OVERRIDE = re.compile(r"(?:giveaway|contest|campaign|promo(?:tion)?|prize|specheli|nagrada|tombola|igra[-_/ ](?:s[-_/ ]nagradi)?|\u0441\u043f\u0435\u0447\u0435\u043b\u0438|\u043d\u0430\u0433\u0440\u0430\u0434)", re.I)
ASSET_OR_TOOL_DISCOVERY = re.compile(r"(?:giveaway[-_/ ]?(?:background|template|generator|software|tool)|comment[-_/ ]?picker|winner[-_/ ]?picker|stock[-_/ ]?(?:photo|vector).{0,40}giveaway)", re.I)


def is_relevant_crawl_url(url: str, context: str = "") -> bool:
    canonical = canonicalize_url(url)
    if not canonical or SKIP_URL.search(canonical):
        return False
    path = unquote(urlsplit(canonical).path).lower()
    path_context = f"{path} {context}"
    if ASSET_OR_TOOL_DISCOVERY.search(path_context):
        return False
    if LOW_VALUE_DISCOVERY.search(path_context) and not CAMPAIGN_OVERRIDE.search(path_context):
        return False
    archive = DATED_ARCHIVE.search(path)
    # Dated blog archives from prior years overwhelmingly contain expired campaigns.
    # Fresh search still covers unusually long-running older pages.
    if archive and int(archive.group(1)) < date.today().year:
        return False
    # The hostname is deliberately excluded: a portal named "specheli" must not make every archive URL relevant.
    return bool(PATH_RELEVANCE.search(path) or URL_WORDS.search(context))


def parse_sitemap(xml: str, source_url: str, limit: int = 200) -> tuple[list[str], list[str]]:
    try:
        root = ET.fromstring(xml)
    except ET.ParseError:
        return [], []
    locations = [node.text.strip() for node in root.iter() if node.tag.rsplit("}", 1)[-1] == "loc" and node.text]
    if root.tag.rsplit("}", 1)[-1] == "sitemapindex":
        return [], [resolved for url in locations if (resolved := canonicalize_url(url, source_url))][:20]
    return [resolved for url in locations if (resolved := canonicalize_url(url, source_url)) and is_relevant_crawl_url(resolved)][:limit], []


def parse_feed(xml: str, source_url: str, limit: int = 100) -> list[SearchResult]:
    results: list[SearchResult] = []
    try:
        root = ET.fromstring(xml)
    except ET.ParseError:
        return results
    for item in (node for node in root.iter() if node.tag.rsplit("}", 1)[-1] in ("item", "entry")):
        children = {child.tag.rsplit("}", 1)[-1]: child for child in item}
        title = (children.get("title").text or "").strip() if children.get("title") is not None else ""
        desc_node = next((children[name] for name in ("description", "summary", "content") if name in children), None)
        desc = "".join(desc_node.itertext()).strip() if desc_node is not None else ""
        link = children.get("link")
        href = (link.get("href") or (link.text or "").strip()) if link is not None else ""
        combined = f"{title} {desc}"
        resolved = canonicalize_url(href, source_url)
        if resolved and is_relevant_crawl_url(resolved, combined):
            results.append(SearchResult(resolved, title, desc[:500], provider="rss"))
        if len(results) >= limit:
            break
    return results


def relevant_links(html: str, base_url: str, limit: int = 50) -> list[str]:
    soup = BeautifulSoup(html, "html.parser")
    canonical_base = canonicalize_url(base_url)
    if not canonical_base:
        return []
    base_host = httpx.URL(canonical_base).host
    links: list[str] = []
    for anchor in soup.find_all("a", href=True):
        url = canonicalize_url(anchor["href"], canonical_base)
        if url and httpx.URL(url).host == base_host and is_relevant_crawl_url(url, anchor.get_text(" ", strip=True)):
            links.append(url)
    return list(dict.fromkeys(links))[:limit]


def terms_link(html: str, base_url: str) -> str:
    soup = BeautifulSoup(html, "html.parser")
    pattern = re.compile(r"(?:официални правила|правила|условия за участие|пълни условия|official rules|terms)", re.I)
    for anchor in soup.find_all("a", href=True):
        if pattern.search(anchor.get_text(" ", strip=True)):
            return canonicalize_url(anchor["href"], base_url) or ""
    return ""


def feed_links(html: str, base_url: str, limit: int = 5) -> list[str]:
    soup = BeautifulSoup(html, "html.parser")
    links: list[str] = []
    for node in soup.find_all("link", href=True):
        kind = str(node.get("type", "")).lower()
        if "rss" in kind or "atom" in kind:
            if resolved := canonicalize_url(node["href"], base_url):
                links.append(resolved)
    return list(dict.fromkeys(links))[:limit]
