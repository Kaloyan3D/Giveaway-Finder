from __future__ import annotations

import sqlite3
from datetime import datetime, timedelta
from pathlib import Path
from urllib.parse import urlsplit


class Cache:
    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.connection = sqlite3.connect(path)
        self.connection.execute("CREATE TABLE IF NOT EXISTS pages (url TEXT PRIMARY KEY, fetched_at TEXT NOT NULL, html TEXT, status INTEGER, etag TEXT, modified TEXT)")
        self.connection.execute("CREATE TABLE IF NOT EXISTS domains (domain TEXT PRIMARY KEY, pages_checked INTEGER DEFAULT 0, giveaways_found INTEGER DEFAULT 0, last_success TEXT)")
        self.connection.commit()

    def get(self, url: str, ttl_hours: int) -> str | None:
        row = self.connection.execute("SELECT fetched_at, html FROM pages WHERE url=?", (url,)).fetchone()
        if row and datetime.fromisoformat(row[0]) >= datetime.now() - timedelta(hours=ttl_hours):
            return row[1]
        return None

    def put(self, url: str, html: str, status: int) -> None:
        self.connection.execute("INSERT OR REPLACE INTO pages(url,fetched_at,html,status) VALUES(?,?,?,?)", (url, datetime.now().isoformat(), html, status))
        self.connection.commit()

    def record_domain(self, url: str, found: bool) -> None:
        domain = urlsplit(url).hostname or ""
        self.connection.execute("INSERT INTO domains(domain,pages_checked,giveaways_found,last_success) VALUES(?,1,?,?) ON CONFLICT(domain) DO UPDATE SET pages_checked=pages_checked+1,giveaways_found=giveaways_found+excluded.giveaways_found,last_success=excluded.last_success", (domain, int(found), datetime.now().isoformat() if found else None))
        self.connection.commit()

    def domain_history(self, domain: str) -> tuple[int, int]:
        row = self.connection.execute("SELECT pages_checked, giveaways_found FROM domains WHERE domain=?", (domain,)).fetchone()
        return (int(row[0]), int(row[1])) if row else (0, 0)

    def close(self) -> None:
        self.connection.close()
