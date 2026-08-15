from __future__ import annotations

from urllib.parse import parse_qsl, urlencode, urljoin, urlsplit, urlunsplit


ALLOWED_SCHEMES = {"http", "https"}
TRACKING_PARAMETERS = {"utm_source", "utm_medium", "utm_campaign", "utm_content", "utm_term", "fbclid", "gclid", "mc_cid", "mc_eid"}


def canonicalize_url(raw_url: object, base_url: str | None = None) -> str | None:
    """Resolve and canonicalize a crawl URL, returning None when it is unsafe/invalid."""
    if not isinstance(raw_url, str):
        return None
    raw = raw_url.strip()
    if not raw or raw.startswith("#"):
        return None
    try:
        resolved = urljoin(base_url, raw) if base_url else raw
        parts = urlsplit(resolved)
    except (TypeError, ValueError):
        return None
    scheme = parts.scheme.lower()
    if scheme not in ALLOWED_SCHEMES or not parts.netloc or not parts.hostname:
        return None
    try:
        port = f":{parts.port}" if parts.port and not ((scheme == "http" and parts.port == 80) or (scheme == "https" and parts.port == 443)) else ""
    except ValueError:
        return None
    host = parts.hostname.lower()
    path = parts.path or "/"
    if path != "/":
        path = path.rstrip("/")
    query = urlencode(sorted((key, value) for key, value in parse_qsl(parts.query, keep_blank_values=True) if key.lower() not in TRACKING_PARAMETERS))
    return urlunsplit((scheme, host + port, path, query, ""))
