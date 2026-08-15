from __future__ import annotations

import html as html_lib
import json
import re
from dataclasses import dataclass, field

from bs4 import BeautifulSoup


@dataclass(slots=True)
class PageContent:
    title: str
    text: str
    organizer: str = ""
    canonical_url: str = ""
    metadata_text: str = ""
    regions: list[tuple[str, str]] = field(default_factory=list)


NOISE_SELECTORS = (
    "nav", "footer", "header", "aside", ".cookie", "#cookie", ".menu", ".navigation", ".sidebar",
    ".related", ".related-posts", ".recommended", ".recommendations", ".breadcrumbs", ".breadcrumb",
    ".post-navigation", ".comments", "#comments", ".share-buttons", ".social-share", ".archive",
    "[class*='related-post']", "[class*='cookie']", "[class*='sidebar']", "[class*='recommend']",
)


def _json_ld(soup: BeautifulSoup) -> tuple[str, str, str, str]:
    title = organizer = description = metadata = ""
    for script in soup.find_all("script", type="application/ld+json"):
        try:
            data = json.loads(script.string or "{}")
        except (json.JSONDecodeError, TypeError):
            continue
        objects = data if isinstance(data, list) else [data]
        for obj in objects:
            if not isinstance(obj, dict):
                continue
            title = title or str(obj.get("headline") or obj.get("name") or "")
            raw_description = str(obj.get("description") or "")
            if raw_description:
                description = description or BeautifulSoup(html_lib.unescape(raw_description), "html.parser").get_text(" ", strip=True)
            publisher = obj.get("publisher") or obj.get("author") or {}
            if isinstance(publisher, dict):
                organizer = organizer or str(publisher.get("name") or "")
            for key in ("datePublished", "dateModified"):
                if obj.get(key):
                    metadata += f" {key}: {obj[key]}"
    return title, organizer, description, metadata.strip()


def _block_text(root) -> str:
    blocks = [node.get_text(" ", strip=True) for node in root.find_all(["h1", "h2", "h3", "h4", "p", "li", "td", "th", "blockquote"])]
    return "\n".join(dict.fromkeys(block for block in blocks if len(block) > 1))


def extract_content(html: str) -> PageContent:
    soup = BeautifulSoup(html, "html.parser")
    ld_title, ld_organizer, ld_description, metadata = _json_ld(soup)
    title = ""
    og_title = soup.find("meta", property="og:title")
    if og_title and og_title.get("content"):
        title = str(og_title["content"])
    elif soup.title:
        title = soup.title.get_text(" ", strip=True)
    title = title or ld_title
    organizer = ld_organizer
    og_site = soup.find("meta", property="og:site_name")
    if og_site and og_site.get("content"):
        organizer = str(og_site["content"])
    canonical = soup.find("link", rel="canonical")
    for node in soup(["script", "style", "noscript", "svg", "iframe", "form"]):
        node.decompose()
    for selector in NOISE_SELECTORS:
        for node in soup.select(selector):
            node.decompose()
    root = soup.find("article") or soup.find("main") or soup.select_one(".entry-content, .post-content, .post-body") or soup.body or soup
    body_text = _block_text(root)
    # Structured descriptions often contain concise deadline text omitted by visual page builders.
    if ld_description and ld_description not in body_text:
        body_text = f"{ld_description}\n{body_text}"
    regions = [("main", body_text)]
    if ld_description:
        regions.insert(0, ("rules", ld_description))
    if metadata:
        regions.append(("metadata", metadata))
    return PageContent(title[:300], body_text[:250_000], organizer[:200], str(canonical.get("href", "")) if canonical else "", metadata[:1000], regions)

