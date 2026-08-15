import asyncio

from giveaway_finder.config import Settings
from giveaway_finder.crawler.fetcher import EthicalFetcher
from giveaway_finder.discovery.feeds import feed_links, parse_sitemap, relevant_links
from giveaway_finder.url_utils import canonicalize_url


def test_relative_and_protocol_relative_urls_are_resolved():
    base = "https://Example.BG/promotions/index.html"
    assert canonicalize_url("/campaign", base) == "https://example.bg/campaign"
    assert canonicalize_url("relative/path", base) == "https://example.bg/promotions/relative/path"
    assert canonicalize_url("//cdn.example.bg/game", base) == "https://cdn.example.bg/game"


def test_invalid_crawl_inputs_are_rejected_without_a_base():
    for raw in ("", "#", "//", "/robots.txt", "relative/path", "javascript:void(0)",
                "mailto:x@example.bg", "tel:+359", "data:text/plain,x", "file:///tmp/x", "://broken"):
        assert canonicalize_url(raw) is None


def test_sitemap_indexes_and_page_links_never_return_unresolved_urls():
    xml = "<sitemapindex><sitemap><loc>/campaign-sitemap.xml</loc></sitemap></sitemapindex>"
    urls, indexes = parse_sitemap(xml, "https://example.bg/sitemap.xml")
    assert urls == []
    assert indexes == ["https://example.bg/campaign-sitemap.xml"]
    html = '<a href="/promo">Promo</a><a href="javascript:void(0)">Bad</a><a href="#rules">Rules</a>'
    assert relevant_links(html, "https://example.bg/listing") == ["https://example.bg/promo"]


def test_feed_discovery_ignores_oembed_and_accepts_actual_rss_atom():
    html = '''
      <link rel="alternate" type="application/json+oembed" href="/wp-json/oembed/1.0/embed">
      <link rel="alternate" type="text/xml+oembed" href="/wp-json/oembed/1.0/embed?format=xml">
      <link rel="alternate" type="application/rss+xml" href="/feed/">
      <link rel="alternate" type="application/atom+xml" href="/atom.xml">
    '''
    assert feed_links(html, "https://example.bg/page") == ["https://example.bg/feed", "https://example.bg/atom.xml"]


class _Response:
    status_code = 200
    text = "User-agent: *\nAllow: /"


class _RecordingClient:
    def __init__(self, *, fail=False):
        self.urls = []
        self.fail = fail

    async def get(self, url):
        self.urls.append(url)
        if self.fail:
            raise RuntimeError("malformed robots response")
        return _Response()


def test_robots_never_receives_a_hostless_robots_url():
    async def exercise():
        fetcher = EthicalFetcher(Settings())
        await fetcher.client.aclose()
        client = _RecordingClient()
        fetcher.client = client
        assert await fetcher._allowed("/bad") == (False, "invalid_url")
        assert client.urls == []
        assert await fetcher._allowed("https://example.bg/page") == (True, "")
        assert client.urls == ["https://example.bg/robots.txt"]

    asyncio.run(exercise())


def test_robots_failure_is_counted_and_does_not_abort_fetch_policy():
    async def exercise():
        fetcher = EthicalFetcher(Settings())
        await fetcher.client.aclose()
        client = _RecordingClient(fail=True)
        fetcher.client = client
        assert await fetcher._allowed("https://example.bg/page") == (True, "")
        assert fetcher.robots_failures == 1
        assert client.urls == ["https://example.bg/robots.txt"]

    asyncio.run(exercise())
