"""FDA Advisory Committee calendar fetcher.

URL hierarchy discovered Day 2:
  meta:    /advisory-committees/committees-and-meeting-materials
            -> 18 top-level committee categories
  drug AC: /advisory-committees/committees-and-meeting-materials/human-drug-advisory-committees
            -> ~12 drug ACs (oncologic, antimicrobial, cardiovascular...)
  per-AC:  /advisory-committees/<ac-slug>/<year>-meeting-materials-<ac-slug>
            -> annual materials page (2023-2026 live; 2010-2022 via Wayback)
  meeting: linked from per-AC year page; usually
            /advisory-committees/<ac-slug>/<date>-meeting-<ac-slug>
            or                          /advisory-committees/<ac-slug>/<date>-meeting-announcement-<ac-slug>

Daemon-free: direct HTTP via httpx with rate limiting (~1.4 req/s default,
well below FDA's documented public threshold). PURE daemon-free (Gate F).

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
DRUG_AC_INDEX_URL = f"{COMMITTEE_INDEX_URL}/human-drug-advisory-committees"
# Device + biologics meta-indexes are wrapped in the top-level committee
# index (no separate landing page). Their relevant child ACs are accessed
# directly by slug for now.
DEVICE_AC_INDEX_URL = f"{COMMITTEE_INDEX_URL}/medical-devices-advisory-committee"  # 404 OK, see _committee_links_from
BIOLOGICS_AC_INDEX_URL = f"{COMMITTEE_INDEX_URL}/blood-products-advisory-committee"  # 404 OK
KNOWN_BIOLOGICS_AC_SLUGS = (
    "vaccines-and-related-biological-products-advisory-committee",
    "blood-products-advisory-committee",
    "cellular-tissue-and-gene-therapies-advisory-committee",
)
KNOWN_OTHER_AC_SLUGS = (
    "pediatric-advisory-committee",
    "risk-communication-advisory-committee",
    "patient-engagement-advisory-committee",
    "digital-health-advisory-committee",
    "food-advisory-committee",
    "veterinary-medicine-advisory-committee",
    "tobacco-products-scientific-advisory-committee",
)

import os
USER_AGENT = os.environ.get(
    "FDA_USER_AGENT",
    "fda-adcomm-briefing-llm research / contact: research@example.com",
)
DEFAULT_RATE_SLEEP_SEC = 0.7  # ~1.4 req/s

# Years targeted for first pass (2023-2026 are on live FDA URLs; 2010-2022
# require Wayback Machine snapshots, handled in Day 3 module).
LIVE_YEARS = (2023, 2024, 2025, 2026)
ARCHIVED_YEARS = tuple(range(2010, 2023))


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


def _committee_links_from(client: httpx.Client, index_url: str) -> list[tuple[str, str]]:
    """Return (slug, page_url) of advisory committees listed on `index_url`.

    Returns empty list on 404 / network error so the caller can continue
    across categories that may have moved or been removed.
    """
    try:
        resp = client.get(index_url)
    except httpx.RequestError:
        return []
    if resp.status_code != 200:
        return []
    soup = BeautifulSoup(resp.text, "lxml")
    out: list[tuple[str, str]] = []
    seen: set[str] = set()
    for a in soup.select("a[href]"):
        href = a.get("href", "")
        text = a.get_text(" ", strip=True)
        if "/advisory-committees/" not in href:
            continue
        if href.endswith("/advisory-committees") or href.endswith("committees-and-meeting-materials"):
            continue
        # Reject the meta drug AC index itself when discovering its children.
        if href.rstrip("/") == DRUG_AC_INDEX_URL.rstrip("/"):
            continue
        if "year" in text.lower() or "meeting materials" in text.lower():
            continue
        # Heuristic: accept links whose anchor text contains "Committee" / "Panel".
        if "committee" not in text.lower() and "panel" not in text.lower():
            continue
        full = urljoin(FDA_BASE, href).split("?")[0].split("#")[0]
        if full in seen:
            continue
        seen.add(full)
        slug = full.rstrip("/").split("/")[-1]
        out.append((slug, full))
    return out


def discover_committees(client: httpx.Client) -> dict[str, list[tuple[str, str]]]:
    """Discover all relevant ACs across drug / device / biologics meta-pages.

    Returns {category: [(slug, page_url), ...]}. Day 2 deliverable.
    Drug ACs come from the live meta-index. Biologics ACs are seeded from a
    hardcoded list because FDA splits them across separate top-level pages
    rather than a single index. Device ACs are deferred to Day 3 (most
    biotech-relevant signal is on drug + biologics ACs).
    """
    drug_raw = _committee_links_from(client, DRUG_AC_INDEX_URL)
    # Filter out non-AC pages (meta-indexes, calendar, membership info).
    skip_slugs = {
        "human-drug-advisory-committees",
        "advisory-committee-calendar",
        "applying-membership-fda-advisory-committees",
        "committees-and-meeting-materials",
    }
    drug = [(s, u) for (s, u) in drug_raw if s not in skip_slugs]
    biologics = [
        (slug, f"{FDA_BASE}/advisory-committees/{slug}")
        for slug in KNOWN_BIOLOGICS_AC_SLUGS
    ]
    other = [
        (slug, f"{FDA_BASE}/advisory-committees/{slug}")
        for slug in KNOWN_OTHER_AC_SLUGS
    ]
    return {"drug": drug, "biologics": biologics, "other": other, "device": []}


def fetch_year_materials(client: httpx.Client, ac_slug: str, year: int) -> list[AdCommMeeting]:
    """Fetch a per-AC year-materials index page and extract meeting links.

    URL convention (FDA-live, 2023-2026):
      /advisory-committees/<ac-slug>/<year>-meeting-materials-<ac-slug>
    """
    url = f"{FDA_BASE}/advisory-committees/{ac_slug}/{year}-meeting-materials-{ac_slug}"
    try:
        resp = client.get(url)
    except httpx.RequestError:
        return []
    if resp.status_code != 200:
        return []
    soup = BeautifulSoup(resp.text, "lxml")
    meetings: list[AdCommMeeting] = []
    for a in soup.select("a[href]"):
        href = a.get("href", "")
        text = a.get_text(" ", strip=True)
        if not text or len(text) < 12:
            continue
        if "/advisory-committees/" not in href:
            continue
        # Skip the year-materials index pages and AC root pages.
        if "meeting-materials-" in href.split("/")[-1] or href.rstrip("/").endswith("advisory-committees"):
            continue
        # Meeting links live either under /advisory-committee-calendar/ or
        # under the AC slug itself (older convention). Both contain
        # "meeting" or a "month-day-year" pattern in the slug.
        last = href.rstrip("/").split("/")[-1].lower()
        if "meeting" not in last and not re.search(r"\d{4}", last):
            continue
        # Skip self-referential / generic anchors.
        if last in ("advisory-committees", "advisory-committee-calendar", ac_slug):
            continue
        full = urljoin(FDA_BASE, href).split("?")[0].split("#")[0]
        iso = _parse_meeting_date(text) or _date_from_url(full)
        # Require a parseable date for retention; undated links are usually
        # navigation chrome (sidebars / footers) rather than real meetings.
        if not iso:
            continue
        meetings.append(AdCommMeeting(
            meeting_id=_slug(f"{iso}-{ac_slug}-{text[:30]}"),
            committee=ac_slug.replace("-", " "),
            title=text,
            meeting_date=iso,
            page_url=full,
            discovered_at_url=url,
        ))
    return _dedup(meetings)


def _date_from_url(url: str) -> str:
    """Extract ISO date from URL slug like '...january-23-2024-meeting-...'."""
    months = {
        "january": 1, "february": 2, "march": 3, "april": 4, "may": 5, "june": 6,
        "july": 7, "august": 8, "september": 9, "october": 10, "november": 11, "december": 12,
    }
    last_seg = url.rstrip("/").split("/")[-1].lower()
    m = re.search(r"([a-z]+)-(\d{1,2})[-,]?-?(\d{4})", last_seg)
    if m and m.group(1) in months:
        try:
            return date(int(m.group(3)), months[m.group(1)], int(m.group(2))).isoformat()
        except ValueError:
            pass
    m = re.search(r"(\d{4})-(\d{2})-(\d{2})", last_seg)
    if m:
        try:
            return date(int(m.group(1)), int(m.group(2)), int(m.group(3))).isoformat()
        except ValueError:
            pass
    return ""


def fetch_live_meetings(
    client: httpx.Client,
    ac_categories: tuple[str, ...] = ("drug", "device", "biologics", "other"),
    years: tuple[int, ...] = LIVE_YEARS,
    sleep_sec: float = DEFAULT_RATE_SLEEP_SEC,
) -> list[AdCommMeeting]:
    """End-to-end live fetch: discover ACs -> fetch each (ac, year) page.

    Logs every meeting to manifest_calendar.jsonl as a side effect.
    Phase 0 Day 2 deliverable.
    """
    M.ensure_data_dir()
    discovered = discover_committees(client)
    time.sleep(sleep_sec)
    all_meetings: list[AdCommMeeting] = []
    for category in ac_categories:
        for slug, _url in discovered.get(category, []):
            for year in years:
                ms = fetch_year_materials(client, slug, year)
                for m in ms:
                    M.append_jsonl("calendar", {
                        **m.to_record(),
                        "ac_slug": slug,
                        "ac_category": category,
                        "year": year,
                    })
                all_meetings.extend(ms)
                time.sleep(sleep_sec)
    return _dedup(all_meetings)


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
