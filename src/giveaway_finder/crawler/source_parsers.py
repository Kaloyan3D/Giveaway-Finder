from __future__ import annotations

from dataclasses import dataclass
from urllib.parse import urlsplit

from bs4 import BeautifulSoup

from .content import PageContent, extract_content


class SourceParser:
    domains: tuple[str, ...] = ()

    def can_handle(self, url: str) -> bool:
        host = (urlsplit(url).hostname or "").removeprefix("www.")
        return any(host == domain or host.endswith("." + domain) for domain in self.domains)

    def extract(self, html: str, url: str) -> PageContent:
        return extract_content(html)


class BulgarianPortalParser(SourceParser):
    domains = ("spechelinagradi.com", "igraiteispechelete.com", "vsichkiigri.bg")

    def extract(self, html: str, url: str) -> PageContent:
        content = extract_content(html)
        soup = BeautifulSoup(html, "html.parser")
        selectors = {
            "spechelinagradi.com": ".post-body, .entry-content, article",
            "igraiteispechelete.com": ".elementor-widget-theme-post-content, .entry-content, article",
            "vsichkiigri.bg": ".single-post-content, .entry-content, article, main",
        }
        host = (urlsplit(url).hostname or "").removeprefix("www.")
        root = soup.select_one(selectors.get(host, "article, main"))
        if root:
            for noise in root.select(".related, .comments, .share-buttons, [class*='related']"):
                noise.decompose()
            portal_text = "\n".join(node.get_text(" ", strip=True) for node in root.find_all(["h1", "h2", "h3", "p", "li", "td"]) if node.get_text(" ", strip=True))
            if len(portal_text) > len(content.text) * .6:
                content.text = portal_text[:250_000]
                # Keep structured rules/description first when it contains useful missing evidence.
                rules = [text for region, text in content.regions if region == "rules"]
                if rules and rules[0] not in content.text:
                    content.text = f"{rules[0]}\n{content.text}"
                content.regions = [("rules", rules[0])] if rules else []
                content.regions.append(("main", portal_text[:250_000]))
                if content.metadata_text:
                    content.regions.append(("metadata", content.metadata_text))
        return content


PARSERS: tuple[SourceParser, ...] = (BulgarianPortalParser(),)


def extract_page(html: str, url: str) -> PageContent:
    for parser in PARSERS:
        if parser.can_handle(url):
            return parser.extract(html, url)
    return extract_content(html)

