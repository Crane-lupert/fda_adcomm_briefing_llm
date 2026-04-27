"""Wayback Machine historical backfill for 2010-2022 AdComm meetings.

FDA per-AC parent pages (e.g. /advisory-committees/human-drug-advisory-committees/<ac-slug>)
themselves curate `web.archive.org/web/<ts>/...` links by year. We fetch
those FDA-curated Wayback URLs (rather than asking the Wayback availability
API which returned no snapshots for guess-constructed URLs).

URL forms encountered:
  2016-2022 (modern):
    web.archive.org/web/<ts>/https://www.fda.gov/advisory-committees/<ac-slug>/<year>-meeting-materials
  2009-2015 (legacy):
    web.archive.org/web/<ts>/http://www.fda.gov/AdvisoryCommittees/CommitteesMeetingMaterials/Drugs/<AC-CamelCase>/...

This module starts with the modern (2016-2022) form, which covers 7 years and
should bring cumulative calendar to >=200 (Phase 0 trigger #1 floor).
"""

from __future__ import annotations

import re
import time
from dataclasses import asdict
from urllib.parse import urljoin

import httpx
from bs4 import BeautifulSoup

from . import manifest as M
from .fda_calendar import (
    AdCommMeeting,
    DEFAULT_RATE_SLEEP_SEC,
    FDA_BASE,
    KNOWN_BIOLOGICS_AC_SLUGS,
    KNOWN_OTHER_AC_SLUGS,
    USER_AGENT,
    _date_from_url,
    _dedup,
    _parse_meeting_date,
    _slug,
    discover_committees,
)

WAYBACK_BASE = "https://web.archive.org"
WAYBACK_PARENT_TEMPLATE_DRUG = (
    "https://www.fda.gov/advisory-committees/human-drug-advisory-committees/{slug}"
)
WAYBACK_PARENT_TEMPLATE_FALLBACK = "https://www.fda.gov/advisory-committees/{slug}"


def _client() -> httpx.Client:
    return httpx.Client(
        headers={"User-Agent": USER_AGENT, "Accept": "text/html,application/xhtml+xml"},
        timeout=60.0,
        follow_redirects=True,
    )


def _strip_wayback(url: str) -> str:
    """Remove the `web.archive.org/web/<ts>/` prefix to get the original URL.

    Also handles the path-only rewritten form (`/web/<ts>/<orig>`) that
    Wayback emits for relative links inside cached pages.
    """
    m = re.match(r"https?://web\.archive\.org/web/\d+[a-z_]*/(.+)", url)
    if m:
        return m.group(1)
    m = re.match(r"/web/\d+[a-z_]*/(.+)", url)
    if m:
        inner = m.group(1)
        return inner if inner.startswith("http") else "https://" + inner.lstrip("/")
    return url


def extract_wayback_year_links(client: httpx.Client, ac_slug: str, *, category: str = "drug") -> list[tuple[int, str]]:
    """Return [(year, wayback_url), ...] from the FDA-curated AC parent page.

    Only retains modern-form (2016-2022) URLs whose underlying FDA URL ends
    in `<year>-meeting-materials`.
    """
    if category == "drug":
        candidates = [WAYBACK_PARENT_TEMPLATE_DRUG.format(slug=ac_slug),
                      WAYBACK_PARENT_TEMPLATE_FALLBACK.format(slug=ac_slug)]
    else:
        candidates = [WAYBACK_PARENT_TEMPLATE_FALLBACK.format(slug=ac_slug)]
    out: list[tuple[int, str]] = []
    for parent in candidates:
        try:
            resp = client.get(parent)
        except httpx.RequestError:
            continue
        if resp.status_code != 200:
            continue
        soup = BeautifulSoup(resp.text, "lxml")
        for a in soup.select("a[href]"):
            href = a.get("href", "")
            text = a.get_text(" ", strip=True)
            if "web.archive.org" not in href:
                continue
            yr_m = re.fullmatch(r"\b(20\d{2})\b", text.strip())
            if not yr_m:
                continue
            year = int(yr_m.group(1))
            # Modern-form filter: archived URL ends in /<year>-meeting OR
            # /<year>-meeting-materials (FDA renamed the path 2018-2020).
            inner = _strip_wayback(href)
            if not re.search(rf"/{year}-meeting(-materials)?\b", inner):
                continue
            out.append((year, href))
        if out:
            break  # parent URL found and produced links
    return out


def fetch_wayback_year_meetings(
    client: httpx.Client,
    ac_slug: str,
    year: int,
    wayback_url: str,
) -> list[AdCommMeeting]:
    """Fetch a Wayback-archived year-materials page and extract meeting links."""
    try:
        resp = client.get(wayback_url)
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
        # Wayback rewrites internal links as web.archive.org/web/<ts>/<orig>.
        # Strip to compare against FDA URL patterns.
        inner = _strip_wayback(href)
        if "/advisory-committees/" not in inner:
            continue
        last = inner.rstrip("/").split("/")[-1].lower()
        if "meeting-materials-" in last or last in ("advisory-committees", "advisory-committee-calendar", ac_slug):
            continue
        if "meeting" not in last and not re.search(r"\d{4}", last):
            continue
        iso = _parse_meeting_date(text) or _date_from_url(inner)
        if not iso:
            continue
        # Store the original FDA URL (not the wayback-prefixed). PDF discovery
        # later may need to fall back to wayback if FDA returns 404 today.
        canonical_url = inner if inner.startswith("http") else urljoin(FDA_BASE, inner)
        meetings.append(AdCommMeeting(
            meeting_id=_slug(f"{iso}-{ac_slug}-{text[:30]}"),
            committee=ac_slug.replace("-", " "),
            title=text,
            meeting_date=iso,
            page_url=canonical_url,
            discovered_at_url=wayback_url,
        ))
    return _dedup(meetings)


def fetch_wayback_backfill(
    ac_categories: tuple[str, ...] = ("drug", "biologics", "other"),
    sleep_sec: float = DEFAULT_RATE_SLEEP_SEC,
) -> list[AdCommMeeting]:
    """End-to-end Wayback backfill. Logs to manifest_calendar.jsonl with source='wayback'."""
    M.ensure_data_dir()
    out: list[AdCommMeeting] = []
    with _client() as c:
        # discover ACs the same way fda_calendar does, then process
        discovered = discover_committees(c)
        for category in ac_categories:
            for slug, _url in discovered.get(category, []):
                year_links = extract_wayback_year_links(c, slug, category=category)
                time.sleep(sleep_sec)
                for year, wb_url in year_links:
                    meetings = fetch_wayback_year_meetings(c, slug, year, wb_url)
                    for m in meetings:
                        M.append_jsonl("calendar", {
                            **m.to_record(),
                            "ac_slug": slug,
                            "ac_category": category,
                            "year": year,
                            "source": "wayback",
                        })
                    out.extend(meetings)
                    time.sleep(sleep_sec)
    return out


def extract_wayback_legacy_year_links(client: httpx.Client, ac_slug: str, *, category: str = "drug") -> list[tuple[int, str]]:
    """Return [(year, wayback_url)] for legacy 2010-2015 archive pages.

    Legacy URL form (pre-2016 FDA):
      web.archive.org/web/<ts>/http://www.fda.gov/AdvisoryCommittees/CommitteesMeetingMaterials/<category>/<AC-CamelCase>/ucm<digit>.htm
    These are linked from the same FDA-curated AC parent page that also has
    the modern Wayback links (handled in extract_wayback_year_links).
    """
    if category == "drug":
        candidates = [WAYBACK_PARENT_TEMPLATE_DRUG.format(slug=ac_slug),
                      WAYBACK_PARENT_TEMPLATE_FALLBACK.format(slug=ac_slug)]
    else:
        candidates = [WAYBACK_PARENT_TEMPLATE_FALLBACK.format(slug=ac_slug)]
    out: list[tuple[int, str]] = []
    for parent in candidates:
        try:
            resp = client.get(parent)
        except httpx.RequestError:
            continue
        if resp.status_code != 200:
            continue
        soup = BeautifulSoup(resp.text, "lxml")
        for a in soup.select("a[href]"):
            href = a.get("href", "")
            text = a.get_text(" ", strip=True)
            if "web.archive.org" not in href:
                continue
            yr_m = re.fullmatch(r"\b(20\d{2})\b", text.strip())
            if not yr_m:
                continue
            year = int(yr_m.group(1))
            # Legacy filter: archived URL contains '/AdvisoryCommittees/CommitteesMeetingMaterials/' AND ucm.htm.
            inner = _strip_wayback(href)
            if "/AdvisoryCommittees/CommitteesMeetingMaterials/" not in inner:
                continue
            if not re.search(r"ucm\d+\.htm", inner, re.I):
                continue
            if year < 2010 or year > 2015:
                continue
            out.append((year, href))
        if out:
            break
    return out


def fetch_wayback_legacy_year_meetings(
    client: httpx.Client,
    ac_slug: str,
    year: int,
    wayback_url: str,
) -> list[AdCommMeeting]:
    """Parse a legacy ucm<id>.htm year-materials Wayback page for meeting links.

    Each meeting on these pages is itself a ucm<id>.htm whose anchor text
    typically contains the meeting date (e.g. 'September 14, 2015 - Meeting
    of the Oncologic Drugs Advisory Committee').
    """
    try:
        resp = client.get(wayback_url)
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
        inner = _strip_wayback(href)
        if "/AdvisoryCommittees/CommitteesMeetingMaterials/" not in inner:
            continue
        if not re.search(r"ucm\d+\.htm", inner, re.I):
            continue
        # Skip charter / roster / vacancies / non-meeting pages.
        text_l = text.lower()
        if any(k in text_l for k in ("charter", "roster", "vacanc", "subscribe", "directions",
                                     "membership", "guidance", "meeting materials")):
            continue
        iso = _parse_meeting_date(text)
        if not iso:
            continue
        # Validate year matches
        if not iso.startswith(str(year)):
            continue
        meetings.append(AdCommMeeting(
            meeting_id=_slug(f"{iso}-{ac_slug}-{text[:30]}"),
            committee=ac_slug.replace("-", " "),
            title=text,
            meeting_date=iso,
            page_url=inner,  # legacy FDA URL (likely 404 today)
            discovered_at_url=wayback_url,
        ))
    return _dedup(meetings)


def fetch_wayback_legacy_backfill(
    ac_categories: tuple[str, ...] = ("drug", "biologics"),
    sleep_sec: float = DEFAULT_RATE_SLEEP_SEC,
) -> list[AdCommMeeting]:
    """End-to-end legacy 2010-2015 Wayback backfill."""
    M.ensure_data_dir()
    out: list[AdCommMeeting] = []
    with _client() as c:
        discovered = discover_committees(c)
        for category in ac_categories:
            for slug, _url in discovered.get(category, []):
                year_links = extract_wayback_legacy_year_links(c, slug, category=category)
                time.sleep(sleep_sec)
                for year, wb_url in year_links:
                    meetings = fetch_wayback_legacy_year_meetings(c, slug, year, wb_url)
                    for m in meetings:
                        M.append_jsonl("calendar", {
                            **m.to_record(),
                            "ac_slug": slug,
                            "ac_category": category,
                            "year": year,
                            "source": "wayback_legacy",
                        })
                    out.extend(meetings)
                    time.sleep(sleep_sec)
    return out


if __name__ == "__main__":
    M.init_global()
    res = fetch_wayback_backfill()
    print(f"Wayback backfill: {len(res)} meetings logged")
