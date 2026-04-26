"""FDA Advisory Committee calendar fetcher.

Source: https://www.fda.gov/advisory-committees/advisory-committee-calendar
        + per-committee meeting archive pages.

Daemon-free: direct HTTP via httpx with rate limiting (1.5 req/s default,
well below FDA's documented public threshold). PURE daemon-free (Gate F ✓).

Phase 0 Day 2 target: >=100 meetings fetched by Day 2 EOD; >=200/480 by Day 5.
"""

from __future__ import annotations

import re
import time
from dataclasses import dataclass, asdict
from datetime import date
from pathlib import Path
from urllib.parse import urljoin

import httpx
from bs4 import BeautifulSoup

from . import manifest as M

FDA_BASE = "https://www.fda.gov"
CALENDAR_URL = f"{FDA_BASE}/advisory-committees/advisory-committee-calendar"
COMMITTEE_INDEX_URL = f"{FDA_BASE}/advisory-committees/committees-and-meeting-materials"

USER_AGENT = "fda-adcomm-briefing-llm research / contact: fawkes4700@gmail.com"
DEFAULT_RATE_SLEEP_SEC = 0.7  # ~1.4 req/s


@dataclass
class AdCommMeeting:
    meeting_id: str          # slug, e.g. "20211004-arthritis-advisory-committee"
    committee: str
    title: str
    meeting_date: str        # ISO YYYY-MM-DD when parseable
    page_url: str
    discovered_at_url: str   # which page surfaced this meeting

    def to_record(self) -> dict:
        return {**asdict(self), "status": "discovered"}


def _client() -> httpx.Client:
    return httpx.Client(
        headers={"User-Agent": USER_AGENT, "Accept": "text/html,application/xhtml+xml"},
        timeout=30.0,
        follow_redirects=True,
    )


def _parse_meeting_date(s: str) -> str:
    """Extract ISO date from FDA-format strings like 'October 4, 2021' or '10/04/2021'."""
    s = s.strip()
    # MM/DD/YYYY
    m = re.search(r"(\d{1,2})/(\d{1,2})/(\d{4})", s)
    if m:
        mm, dd, yyyy = (int(x) for x in m.groups())
        try:
            return date(yyyy, mm, dd).isoformat()
        except ValueError:
            pass
    # Month DD, YYYY
    months = {
        "january": 1, "february": 2, "march": 3, "april": 4, "may": 5, "june": 6,
        "july": 7, "august": 8, "september": 9, "october": 10, "november": 11, "december": 12,
    }
    m = re.search(r"([A-Za-z]+)\s+(\d{1,2}),?\s+(\d{4})", s)
    if m:
        mn, dd, yyyy = m.group(1).lower(), int(m.group(2)), int(m.group(3))
        if mn in months:
            try:
                return date(yyyy, months[mn], dd).isoformat()
            except ValueError:
                pass
    return ""


def _slug(s: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")
    return s[:80]


def fetch_calendar_page(client: httpx.Client, url: str = CALENDAR_URL) -> list[AdCommMeeting]:
    """Parse the live FDA AdComm calendar landing page.

    The current calendar page lists upcoming + recent meetings; historical
    archive lives behind individual committee pages (fetched separately by
    fetch_committee_archive).
    """
    resp = client.get(url)
    resp.raise_for_status()
    soup = BeautifulSoup(resp.text, "lxml")
    meetings: list[AdCommMeeting] = []
    for a in soup.select("a[href]"):
        href = a.get("href", "")
        text = a.get_text(" ", strip=True)
        # Heuristic: meeting-announcement links contain a date-and-committee phrasing.
        if not text or len(text) < 20:
            continue
        if "/advisory-committees/advisory-committee-calendar/" not in href:
            continue
        if "advisory-committee-meeting-announcement" not in href.lower() and "panel-advisory-committee-meeting" not in href.lower():
            continue
        full = urljoin(FDA_BASE, href)
        iso = _parse_meeting_date(text)
        # Committee inferred from text up to "Advisory Committee"
        committee_m = re.search(r"([A-Za-z &/-]+?Advisory Committee)", text)
        committee = committee_m.group(1).strip() if committee_m else ""
        meetings.append(AdCommMeeting(
            meeting_id=_slug(f"{iso or 'undated'}-{committee or text[:40]}"),
            committee=committee,
            title=text,
            meeting_date=iso,
            page_url=full,
            discovered_at_url=url,
        ))
    return _dedup(meetings)


def _dedup(meetings: list[AdCommMeeting]) -> list[AdCommMeeting]:
    seen: set[str] = set()
    out: list[AdCommMeeting] = []
    for m in meetings:
        if m.page_url in seen:
            continue
        seen.add(m.page_url)
        out.append(m)
    return out


def discover_committees(client: httpx.Client) -> list[str]:
    """Return URLs of per-committee meeting-materials index pages.

    These pages typically link to historical meetings (e.g. 2010-2026 archive
    needed to hit N=480 sample). Day 2 deliverable.
    """
    resp = client.get(COMMITTEE_INDEX_URL)
    resp.raise_for_status()
    soup = BeautifulSoup(resp.text, "lxml")
    urls: list[str] = []
    for a in soup.select("a[href]"):
        href = a.get("href", "")
        text = a.get_text(" ", strip=True).lower()
        if "advisory committee" not in text and "panel" not in text:
            continue
        if "/advisory-committees/" not in href:
            continue
        if "advisory-committee-calendar" in href:
            continue
        full = urljoin(FDA_BASE, href)
        if full not in urls:
            urls.append(full)
    return urls


def fetch_dry_run(limit: int = 10, sleep_sec: float = DEFAULT_RATE_SLEEP_SEC) -> list[AdCommMeeting]:
    """Day 1 dry-run: parse landing page, log first `limit` meetings to manifest."""
    M.ensure_data_dir()
    with _client() as c:
        landing = fetch_calendar_page(c)
        time.sleep(sleep_sec)
    out = landing[:limit]
    for m in out:
        M.append_jsonl("calendar", m.to_record())
    return out


if __name__ == "__main__":
    import json as _j
    M.init_global()
    sample = fetch_dry_run(limit=10)
    print(_j.dumps([asdict(m) for m in sample], indent=2, ensure_ascii=False))
    print(f"\nFetched {len(sample)} meetings (dry-run).")
