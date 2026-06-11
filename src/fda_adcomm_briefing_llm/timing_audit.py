"""Realistic timing audit module (F1 specific, Phase 0 trigger #6).

Per phase0-plan §7: briefing publish timestamp must agree across >=2 of
3 sources before backtesting can claim production-grade execution.

3 sources:
  (i)  FDA.gov AdComm meeting page (HTML metadata: og:updated_time,
       article:published_time)
  (ii) Cached PDF metadata (Creation/ModDate via PyPDF2)
  (iii) Federal Register cross-reference (https://www.federalregister.gov)

Day 5-6: full audit on n=10 dry-run subset.
Day 4: skeleton + (i) HTML metadata extractor (cheapest signal).
"""

from __future__ import annotations

import json
import re
import sys
from dataclasses import dataclass, asdict
from datetime import datetime, timezone
from pathlib import Path

import httpx
from bs4 import BeautifulSoup

from . import manifest as M

import os
USER_AGENT = os.environ.get(
    "FDA_USER_AGENT",
    "fda-adcomm-briefing-llm research / contact: research@example.com",
)


@dataclass
class TimingRecord:
    meeting_id: str
    fda_html_published_iso: str = ""        # source (i)
    fda_html_modified_iso: str = ""
    pdf_creation_iso: str = ""              # source (ii)
    pdf_mod_iso: str = ""
    federal_register_iso: str = ""          # source (iii)
    sources_agreeing: int = 0
    consensus_iso: str = ""
    status: str = "pending"


def _client() -> httpx.Client:
    return httpx.Client(headers={"User-Agent": USER_AGENT}, timeout=30.0, follow_redirects=True)


def fetch_html_timestamps(client: httpx.Client, meeting_url: str) -> tuple[str, str]:
    """Return (published_iso, modified_iso) from FDA meeting page meta tags."""
    try:
        resp = client.get(meeting_url)
    except httpx.RequestError:
        return "", ""
    if resp.status_code != 200:
        return "", ""
    soup = BeautifulSoup(resp.text, "lxml")
    pub = ""
    mod = ""
    for prop, target in [("article:published_time", "pub"), ("article:modified_time", "mod"),
                         ("og:updated_time", "mod")]:
        m = soup.find("meta", attrs={"property": prop})
        if not m or not m.get("content"):
            continue
        iso = _normalize_fda_timestamp(m["content"])
        if target == "pub" and not pub:
            pub = iso
        elif target == "mod" and not mod:
            mod = iso
    return pub, mod


def _normalize_fda_timestamp(s: str) -> str:
    """FDA emits 'Fri, 01/24/2025 - 17:55' style. Normalize to ISO-8601 UTC."""
    s = s.strip()
    # Standard ISO-8601 already?
    try:
        dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc).isoformat()
    except ValueError:
        pass
    # FDA's odd format: 'Fri, 01/24/2025 - 17:55'
    m = re.match(r"\w+,\s*(\d{1,2})/(\d{1,2})/(\d{4})\s*-\s*(\d{1,2}):(\d{2})", s)
    if m:
        mm, dd, yyyy, h, mi = (int(x) for x in m.groups())
        try:
            return datetime(yyyy, mm, dd, h, mi, tzinfo=timezone.utc).isoformat()
        except ValueError:
            return ""
    return ""


def extract_pdf_timestamps(local_pdf_path: str | Path) -> tuple[str, str]:
    """Return (creation_iso, mod_iso) via pdfminer.six metadata."""
    try:
        from pdfminer.pdfparser import PDFParser
        from pdfminer.pdfdocument import PDFDocument
    except Exception:
        return "", ""
    try:
        with open(local_pdf_path, "rb") as f:
            parser = PDFParser(f)
            doc = PDFDocument(parser)
            md = doc.info[0] if doc.info else {}
            creation = _decode_pdf_date(md.get(b"CreationDate", b""))
            modd = _decode_pdf_date(md.get(b"ModDate", b""))
            return creation, modd
    except Exception:
        return "", ""


def _decode_pdf_date(raw: bytes) -> str:
    """PDF date format: D:YYYYMMDDHHmmSSOhh'mm'."""
    if not raw:
        return ""
    try:
        s = raw.decode("ascii", errors="ignore")
    except Exception:
        return ""
    m = re.match(r"D?:?(\d{4})(\d{2})(\d{2})(\d{2})?(\d{2})?(\d{2})?", s)
    if not m:
        return ""
    yyyy, mm, dd = (int(g) for g in m.group(1, 2, 3))
    h = int(m.group(4) or "0")
    mi = int(m.group(5) or "0")
    se = int(m.group(6) or "0")
    try:
        return datetime(yyyy, mm, dd, h, mi, se, tzinfo=timezone.utc).isoformat()
    except ValueError:
        return ""


FEDREG_BASE = "https://www.federalregister.gov/api/v1/documents.json"


def fetch_federal_register_date(client: httpx.Client, meeting_date_iso: str, committee: str) -> str:
    """Search Federal Register for the FDA AdComm meeting announcement.

    FDA publishes a notice in FR ~30 days before each AdComm meeting.
    We search by date window + agency=fda + committee keyword.
    """
    if not meeting_date_iso:
        return ""
    try:
        meeting_dt = datetime.fromisoformat(meeting_date_iso)
    except ValueError:
        return ""
    # Search 60 days before to 5 days after the meeting date.
    from datetime import timedelta
    pub_after = (meeting_dt - timedelta(days=60)).date().isoformat()
    pub_before = (meeting_dt + timedelta(days=5)).date().isoformat()
    keyword = committee.split()[0] if committee else "advisory committee"
    params = {
        "conditions[agencies][]": "food-and-drug-administration",
        "conditions[publication_date][gte]": pub_after,
        "conditions[publication_date][lte]": pub_before,
        "conditions[term]": f"{keyword} advisory committee meeting",
        "fields[]": "publication_date",
        "per_page": 5,
    }
    try:
        resp = client.get(FEDREG_BASE, params=params, timeout=20.0)
    except httpx.RequestError:
        return ""
    if resp.status_code != 200:
        return ""
    try:
        data = resp.json()
    except ValueError:
        return ""
    results = data.get("results", [])
    if not results:
        return ""
    pub = results[0].get("publication_date", "")
    if pub:
        try:
            return datetime.fromisoformat(pub).replace(tzinfo=timezone.utc).isoformat()
        except ValueError:
            return ""
    return ""


def consensus(record: TimingRecord, *, tolerance_days: int = 2) -> tuple[int, str]:
    """Count how many of the 3 sources agree within `tolerance_days`.

    Returns (sources_agreeing, consensus_iso). Consensus = median if 2+ agree.
    """
    candidates = []
    for k in ("fda_html_published_iso", "fda_html_modified_iso",
              "pdf_creation_iso", "federal_register_iso"):
        v = getattr(record, k, "")
        if v:
            try:
                candidates.append((k, datetime.fromisoformat(v.replace("Z", "+00:00"))))
            except ValueError:
                pass
    if not candidates:
        return 0, ""
    if len(candidates) == 1:
        return 1, candidates[0][1].isoformat()
    # group by date proximity
    candidates.sort(key=lambda x: x[1])
    best_n = 1
    best_iso = candidates[0][1].isoformat()
    for i, (_, ti) in enumerate(candidates):
        n = sum(1 for _, tj in candidates if abs((tj - ti).days) <= tolerance_days)
        if n > best_n:
            best_n = n
            best_iso = ti.isoformat()
    return best_n, best_iso


def audit_meeting(client: httpx.Client, meeting_record: dict, briefing_paths: list[str]) -> TimingRecord:
    """Run all 3 sources for one meeting + its briefings."""
    rec = TimingRecord(meeting_id=meeting_record.get("meeting_id", ""))
    pub, mod = fetch_html_timestamps(client, meeting_record.get("page_url", ""))
    rec.fda_html_published_iso = pub
    rec.fda_html_modified_iso = mod
    for p in briefing_paths:
        c_iso, m_iso = extract_pdf_timestamps(p)
        if c_iso:
            rec.pdf_creation_iso = c_iso
            rec.pdf_mod_iso = m_iso
            break
    # Source (iii) Federal Register
    rec.federal_register_iso = fetch_federal_register_date(
        client,
        meeting_record.get("meeting_date", ""),
        meeting_record.get("committee", ""),
    )
    rec.sources_agreeing, rec.consensus_iso = consensus(rec)
    rec.status = "audited" if rec.sources_agreeing >= 2 else "insufficient"
    return rec


def run_dry_run(n: int = 10) -> list[TimingRecord]:
    """Audit timing on n meetings that have at least one downloaded PDF."""
    M.ensure_data_dir()
    bf = M.read_jsonl("briefing_fetch")
    by_meeting: dict[str, list[str]] = {}
    for r in bf:
        if r.get("status") in ("parsed", "parsed_cached", "downloaded", "cached"):
            local = r.get("local_path")
            if local:
                by_meeting.setdefault(r["meeting_id"], []).append(local)
    cal = {r["meeting_id"]: r for r in M.read_jsonl("calendar")}
    out: list[TimingRecord] = []
    with _client() as c:
        for mid, locals_ in list(by_meeting.items())[:n]:
            mrec = cal.get(mid)
            if not mrec:
                continue
            tr = audit_meeting(c, mrec, locals_)
            M.append_jsonl("timing_audit", asdict(tr))
            out.append(tr)
    return out


if __name__ == "__main__":
    res = run_dry_run(n=10)
    summary = {
        "n": len(res),
        "audited": sum(1 for r in res if r.status == "audited"),
        "insufficient": sum(1 for r in res if r.status == "insufficient"),
        "median_sources_agreeing": sorted([r.sources_agreeing for r in res])[len(res)//2] if res else 0,
    }
    print(json.dumps(summary, indent=2))
