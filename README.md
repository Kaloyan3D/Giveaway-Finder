# Bulgarian Giveaway Finder

Bulgarian Giveaway Finder is a manually run Windows desktop utility for **wide public-web giveaway discovery**. It searches public pages, known sources, sitemaps, RSS/Atom feeds, and relevant internal links; then applies deterministic Bulgarian/English parsing rules and creates a reviewable Excel workbook. It uses no AI, LLM, embedding service, paid content-understanding API, server, account, scheduler, or telemetry.

It is intentionally not described as a complete index of every giveaway. Search engines can block automated result pages, websites change, and social networks often hide content behind login or JavaScript.

## Quick start

After downloading or cloning this repository on Windows 10/11:

1. Open `release-v1.2\GiveawayFinder\`.
2. Double-click `GiveawayFinder.exe`.
3. Leave **Deep search** off for a normal run and click **START SEARCH**.
4. Use **OPEN EXCEL** when the run finishes.

After building the executable locally, use the equivalent folder under `dist`:

1. Open `dist\GiveawayFinder\`.
2. Double-click `GiveawayFinder.exe`.
3. Leave **Deep search** off for a normal run and click **START SEARCH**.
4. Use **OPEN EXCEL** when the run finishes.

The executable does not require Python on the destination Windows 10/11 computer. Keep the complete `GiveawayFinder` folder together because the reliable one-folder PyInstaller format is used.

## What it does

The pipeline performs these bounded phases:

1. Runs editable Bulgarian search queries with DuckDuckGo HTML and Bing HTML fallback.
2. Adds editable known pages/feeds/sitemaps and probes a limited set of discovered domains for `sitemap.xml`.
3. Deduplicates and normalizes URLs, removing common tracking parameters.
4. Fetches public HTML with redirects, timeouts, retries, response-size limits, robots.txt checks, global/per-domain concurrency, delays, and failing-domain suppression.
5. Extracts readable headings, paragraphs, lists, and tables without executing page scripts.
6. Finds relevant internal links and declared RSS/Atom feeds without crawling whole sites.
7. Classifies campaigns, dates, Bulgarian eligibility, prizes, purchase/receipt requirements, age, and participation steps with regex and weighted rules.
8. Removes duplicates, excludes expired/foreign-only campaigns from the active sheet, ranks results, and writes Excel.

The accuracy layer also classifies campaign listings, categories, policy/utility pages, articles, and discount/loyalty pages. Listing pages remain useful for discovering child links but are never exported as campaigns. High-value Bulgarian giveaway portals use lightweight source-specific main-content extraction.

Version 1.2 also separates giveaway tools, winner pickers, directories, and generic service pages from participant-facing campaigns. Deep discovery uses bounded per-domain expansion informed by historical yield, while direct high-relevance search results remain eligible for normal validation. Inaccessible social results reuse the core contextual date parser so explicit campaign periods can be classified without treating post or winner-announcement dates as deadlines.

Export gating requires campaign intent—not isolated words such as `спечели`, `игра`, or `награда`. Calls to participate, entry actions, rules, draws, campaign periods, or prizes offered to participants provide that intent. Generic portal homepages, feeds, sitemaps, historical campaigns, award news, editorial hypotheticals, and infographics remain non-exportable.

Inaccessible search results retain their title/snippet/URL and can be placed in **Needs Review**. PDF rules URLs are preserved but PDFs are not downloaded or parsed in version 1.

## Excel workbook

Every run creates `output\giveaways_YYYY-MM-DD_HHMMSS.xlsx` with:

- **New - External** — confirmed active campaigns that are not known-source-only.
- **Active Giveaways** — active/upcoming, Bulgaria-relevant campaigns with clickable source and terms URLs.
- **External - Needs Review** — promising external/social discoveries requiring manual verification.
- **Needs Review** — potentially useful items with unknown dates, unclear Bulgarian eligibility, inaccessible pages, or weak evidence.
- **Expired** — detected expired campaigns, useful for source evaluation.
- **Run Summary** — queries, URLs, downloads, failures, results, duplicates, and domains.

Scraped cell text beginning with `=`, `+`, `-`, or `@` is escaped to prevent Excel formula injection.

Needs Review includes deadline evidence, eligibility evidence, and classification reasons. Active results include **Other Sources** when cross-domain duplicates were merged.

`Source Novelty` is independent from source quality: `EXTERNAL` means independently discovered outside configured customer domains, `SOCIAL` means a public Facebook/Instagram URL found through a search index, and `KNOWN` means customer-source-only. Configure customer domains with `known_customer_domains` in `config\settings.json`. General queries retain those domains; external-discovery queries automatically add `-site:` exclusions. Social discovery never logs in or bypasses platform controls, and strong indexed snippets are retained for manual review when the page cannot be fetched.

## Run from source

Python 3.11 or newer is required for development.

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
$env:PYTHONPATH = "src"
python -m giveaway_finder
```

CLI modes:

```powershell
python -m giveaway_finder --run
python -m giveaway_finder --run --deep --force-fresh
python -m giveaway_finder --demo
```

Demo mode does not use the internet. It processes `fixtures\` and produces a demo workbook.

## Build the Windows executable

From Command Prompt:

```bat
build_exe.bat
```

The script creates `.venv`, installs dependencies, runs all tests, and only then builds:

```text
dist\GiveawayFinder\GiveawayFinder.exe
```

The app copies default configuration beside the executable on first launch. Runtime files are always written beside the executable in `config\`, `output\`, `logs\`, and `data\`; nothing is written into PyInstaller's temporary/internal bundle.

## Configuration

Configuration is UTF-8 JSON and can be edited without rebuilding:

- `config\queries.json`: normal/deep query templates. `{month}`, `{year}`, and `{next_year}` are expanded dynamically using the Europe/Sofia date and Bulgarian month names.
- `config\sources.json`: known `page`, `rss`, or `sitemap` sources with `name`, `url`, `enabled`, and `type`.
- `config\settings.json`: result/page/domain limits, concurrency, delay, timeout, page-size limit, cache TTL, classifier thresholds, and provider order.

Normal mode uses 20 focused queries and a 500-page ceiling. Deep mode adds query variants and raises bounded page/domain limits; it is not an unrestricted crawler.

The Run Summary reports unique discovered URLs by search, sitemap, RSS, internal link, and known source. URL candidates are filtered before enqueueing: account/login, policy, contact, author/tag/archive, pagination, search, cart/checkout, static assets, and old dated portal archives are suppressed. Fresh search results can still discover unusually long-running older campaigns.

## Parsing support

Dates include `31.08.2026`, `31/08/2026`, `31-08-2026`, ISO dates, Bulgarian month names, ordinal forms such as `31-ви август`, English month-first dates, omitted-year dates, and Bulgarian/English ranges. Context terms distinguish starts, deadlines, draws, and winner announcements. Omitted years use a conservative rollover rule.

Every detected date is scored as deadline, start, draw, winner announcement, publication, or unknown using its sentence and page region. Strong phrases such as `Краен срок` dominate publication/sidebar dates; decimal measurements such as `12.5 Ah` and sports fractions are not treated as dates. Low-confidence past dates are routed to review instead of automatically marking a campaign expired.

Eligibility recognizes explicit Bulgarian territory/residence phrases, Bulgarian language/domain/currency supporting evidence, and explicit foreign-only restrictions. Requirements include follow, like, comment, share, tag friends, register, receipt, purchase, SMS, email, and subscription. Minimum purchase values in BGN and common minimum-age wording are extracted when present. Uncertain values are left unknown rather than invented.

Trusted giveaway domains are configurable in `config\settings.json`. Trust adds evidence only when combined with a strong giveaway title and future deadline; it never overrides an explicit foreign-only restriction.

Prize extraction prefers structured/source-specific values, explicit prize sentences, other strong prize clauses, and finally strong title-derived phrases such as `Спечели пътуване до Бали`. Contact, courier, address, delivery, and personal-data instructions are rejected as prize candidates.

Prize text is stopped before participation, registration, purchase, receipt, and URL instructions. Minimum purchase amounts require an explicit currency plus minimum/purchase-value context, preventing IDs, telephone numbers, counters, exchange-rate decimals, and product numbers from becoming amounts.

The quality score is a ranking heuristic based on giveaway relevance, Bulgaria evidence, date confidence, and information completeness. It is not a probability of winning.

## Cache and local history

`data\giveaway_finder.db` is a local SQLite database. It caches page HTML for the configured TTL and tracks domain pages checked, giveaways found, and last success. Discovery queries still run on every normal search so caching does not prevent new campaigns from being found. **Force fresh pages** bypasses cached HTML.

## Crawler ethics and security

The app reads public pages only, identifies itself, honors robots.txt decisions, rate-limits requests, limits response sizes, never executes scraped scripts, never follows arbitrary downloads, and does not bypass CAPTCHA/login/access controls. One provider/domain failure does not abort the run.

## Tests

```powershell
python -m pytest -q
```

Tests cover Bulgarian and English dates/ranges, role-aware deadline/winner parsing, statuses, eligibility and foreign-only rejection, relevance/historical rejection, purchase/amount/receipt/age/actions, URL normalization, fuzzy deduplication, HTML/feed/sitemap extraction, Excel sheets/hyperlinks, and formula-injection protection.

## Limitations and troubleshooting

- DuckDuckGo or Bing HTML can rate-limit, change markup, or return no results. The configured fallback continues; known-source/feed/sitemap discovery remains available.
- Facebook, Instagram, and TikTok are not scraped behind login and no anti-detection methods are used. Indexed snippets and public URLs are retained for review.
- JavaScript-only content may be sparse and is marked for review. No browser is bundled, keeping the release smaller and more reliable.
- CAPTCHA, 401/403, and robots exclusions are not bypassed.
- Network errors are logged under `logs\`. A run can still produce an empty/partial workbook.
- If Excel cannot be written, close any existing workbook with the same name and verify that the release directory is writable.
- Config JSON errors fall back to safe defaults; compare with the source defaults if queries disappear.

Practical future improvements are source-specific parsers for consistently valuable Bulgarian retailers, optional PDF rules parsing, and carefully tested additional public search providers.
