"""Drug name -> NDA/BLA holder -> biotech sponsor ticker mapping.

3-stage fallback chain (per phase0-plan §7):
  1. drugs@FDA via openFDA API (https://api.fda.gov/drug/drugsfda.json) —
     returns NDA/BLA holder for proprietary brand names; this is the
     authoritative source for "who is the sponsor".
  2. Orange Book endpoint (also via openFDA) — backup for established drugs.
  3. filer_ontology (shared_utils) — last-resort name-fuzzy-match fallback.

After holder name is resolved, map to ticker via:
  - SEC EDGAR full-text search (DENIED by Gate F — see .claude/settings.json)
    -> use yfinance.Ticker(name) as a quick check, or maintain a hand-coded
    holder->ticker dict for the top biotech AdComm sponsors observed in
    Phase 0 dry-run (drugs@FDA gives company name, not ticker).

Day 4: drugs@FDA endpoint client + holder lookup. Holder->ticker mapping
deferred to Day 5 once the drug list is concrete.
"""

from __future__ import annotations

import json
import re
import sys
import time
from dataclasses import dataclass, asdict
from pathlib import Path
from typing import Iterable

import httpx

from . import manifest as M

_COORD_SHARED = Path("<internal>/portfolio-coordination/shared-utils")
if str(_COORD_SHARED) not in sys.path:
    sys.path.insert(0, str(_COORD_SHARED))

OPENFDA_BASE = "https://api.fda.gov"
DRUGSFDA_ENDPOINT = f"{OPENFDA_BASE}/drug/drugsfda.json"
import os
USER_AGENT = os.environ.get(
    "FDA_USER_AGENT",
    "fda-adcomm-briefing-llm research / contact: research@example.com",
)


@dataclass
class DrugSponsorRecord:
    meeting_id: str
    drug_name: str
    nda_or_bla: str = ""
    sponsor_name: str = ""
    sponsor_ticker: str = ""
    source: str = "drugsfda"   # drugsfda | orange_book | filer_ontology | manual
    confidence: float = 0.0    # 0..1, populated by lookup function
    status: str = "pending"


def _client() -> httpx.Client:
    return httpx.Client(
        headers={"User-Agent": USER_AGENT},
        timeout=30.0,
        follow_redirects=True,
    )


def lookup_drugsfda(client: httpx.Client, drug_name: str, *, sleep_sec: float = 0.3) -> dict:
    """Query openFDA drugsfda for a drug brand name. Returns first match dict.

    Empty dict on no-match. Rate-limited (openFDA: 240 req/min anonymous).
    """
    if not drug_name or len(drug_name) < 2:
        return {}
    # Try exact match on openfda.brand_name first; fallback to substring.
    queries = [
        f'openfda.brand_name:"{drug_name}"',
        f'products.brand_name:"{drug_name}"',
    ]
    for q in queries:
        try:
            resp = client.get(DRUGSFDA_ENDPOINT, params={"search": q, "limit": 1})
        except httpx.RequestError:
            continue
        if resp.status_code != 200:
            continue
        try:
            data = resp.json()
        except ValueError:
            continue
        results = data.get("results", [])
        if results:
            time.sleep(sleep_sec)
            return results[0]
        time.sleep(sleep_sec)
    return {}


def parse_holder_from_drugsfda(rec: dict) -> tuple[str, str]:
    """Return (sponsor_name, nda_or_bla_id) from a drugsfda record."""
    holder = rec.get("sponsor_name") or ""
    app_no = rec.get("application_number", "")
    return holder, app_no


def extract_drug_candidates_from_text(text: str, *, max_candidates: int = 8) -> list[str]:
    """Naive extractor: return capitalized words near 'briefing' / 'application'.

    Day 4 stub. Day 5 will replace with an LLM-prompt extractor for higher
    recall (FDA briefing docs do not always use the brand name in obvious
    positions; e.g. 'investigational product BCD-001' is common in Phase 3).
    """
    candidates: list[str] = []
    seen: set[str] = set()
    # Look for trademark-style names (Capitalized + ® or ™ marker) first.
    for m in re.finditer(r"\b([A-Z][a-zA-Z]{3,20})\s*(?:®|™|\(R\)|\(TM\))", text[:50_000]):
        name = m.group(1)
        if name not in seen:
            seen.add(name)
            candidates.append(name)
    # Fall back to capitalized 2-word product names (e.g. 'Keytruda').
    for m in re.finditer(r"\b([A-Z][a-z]{4,15})\b", text[:50_000]):
        name = m.group(1)
        if name not in seen and name.lower() not in (
            "advisory", "committee", "briefing", "background", "summary",
            "section", "table", "figure", "october", "november", "december",
            "january", "february", "march", "april", "august", "september",
            "study", "clinical", "patient", "analysis", "treatment",
            "endpoint", "primary", "secondary", "subject", "population",
        ):
            seen.add(name)
            candidates.append(name)
            if len(candidates) >= max_candidates:
                break
    return candidates[:max_candidates]


def map_meeting_drug_to_sponsor(
    client: httpx.Client,
    meeting_id: str,
    parsed_text: str,
) -> list[DrugSponsorRecord]:
    """End-to-end mapping for a single meeting's parsed briefing text.

    Returns DrugSponsorRecord(s) — one per high-confidence drug found.
    """
    candidates = extract_drug_candidates_from_text(parsed_text)
    out: list[DrugSponsorRecord] = []
    for name in candidates:
        rec = lookup_drugsfda(client, name)
        if not rec:
            continue
        holder, app_no = parse_holder_from_drugsfda(rec)
        if not holder:
            continue
        out.append(DrugSponsorRecord(
            meeting_id=meeting_id,
            drug_name=name,
            nda_or_bla=app_no,
            sponsor_name=holder,
            source="drugsfda",
            confidence=0.7,  # exact brand match; downgraded for substring later
            status="resolved",
        ))
    return out


def run_sample(briefing_records: Iterable[dict], limit: int = 20) -> list[DrugSponsorRecord]:
    """Day 4 dry-run: process up to `limit` parsed briefings.

    Logs each DrugSponsorRecord to manifest_drug_sponsor.jsonl.
    """
    M.ensure_data_dir()
    out: list[DrugSponsorRecord] = []
    n = 0
    with _client() as c:
        for r in briefing_records:
            if n >= limit:
                break
            parsed = r.get("parsed_path")
            if not parsed or not Path(parsed).exists():
                continue
            text = Path(parsed).read_text(encoding="utf-8", errors="ignore")
            mappings = map_meeting_drug_to_sponsor(c, r["meeting_id"], text)
            for m in mappings:
                M.append_jsonl("drug_sponsor", asdict(m))
            out.extend(mappings)
            n += 1
    return out


if __name__ == "__main__":
    print(json.dumps({"module": "drug_sponsor", "status": "skeleton ready"}, indent=2))
