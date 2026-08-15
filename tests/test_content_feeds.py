from giveaway_finder.crawler.content import extract_content
from giveaway_finder.discovery.feeds import parse_feed, parse_sitemap, relevant_links


def test_content_excludes_scripts_and_navigation():
    page = extract_content("<html><head><title>Игра</title></head><body><nav>Меню</nav><main><h1>Спечели</h1><p>Награда телефон</p><script>bad()</script></main></body></html>")
    assert page.title == "Игра"
    assert "Спечели" in page.text and "bad" not in page.text and "Меню" not in page.text


def test_sitemap_filters_irrelevant_urls():
    xml = "<urlset><url><loc>https://x.bg/about</loc></url><url><loc>https://x.bg/promo/game</loc></url></urlset>"
    urls, indexes = parse_sitemap(xml, "https://x.bg/sitemap.xml")
    assert urls == ["https://x.bg/promo/game"] and not indexes


def test_rss_keyword_filter():
    xml = "<rss><channel><item><title>Игра с награди</title><link>https://x.bg/game</link><description>Спечели</description></item></channel></rss>"
    assert parse_feed(xml, "https://x.bg/feed.xml")[0].url == "https://x.bg/game"


def test_internal_links_bounded_to_host():
    html = '<a href="/promotions/game">Игра</a><a href="https://other.bg/giveaway">Giveaway</a>'
    assert relevant_links(html, "https://x.bg/") == ["https://x.bg/promotions/game"]

