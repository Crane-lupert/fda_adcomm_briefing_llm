"""n=10 full-pipeline dryrun for Phase 0 trigger #2 evaluation.

Stages (each scored pass/fail per meeting):
  1. calendar_ok         — meeting record exists in manifest_calendar
  2. briefing_parsed     — at least 1 briefing parsed_path exists w/ text >=5KB
  3. classified_2axis    — concern_density LOW/MED/HIGH from oracle dispatch
  4. drug_extracted      — LLM extractor produced >=1 drug for the meeting
  5. sponsor_resolved    — drug->sponsor name resolved
  6. ticker_mapped       — sponsor name mapped to a yfinance-tradable ticker
  7. car_computed        — abnormal return computed around meeting_date

Trigger #2 PASS = >=7/10 reach stage 7 (full pipeline) OR a stage-reach
quality threshold per phase0-plan §4 trigger #2 ("pass < 7/10 -> 1회 보강").
"""

from __future__ import annotations

import json
from dataclasses import dataclass, asdict
from datetime import date, datetime, timedelta
from pathlib import Path

from . import manifest as M

# Manual sponsor name → US-tradable ticker mapping for top biotech AdComm sponsors.
# Intentionally small + curated (not exhaustive); meetings whose sponsor isn't
# in this dict score sponsor_resolved=True but ticker_mapped=False.
SPONSOR_TICKER_MAP = {
    "novavax": "NVAX",
    "moderna": "MRNA",
    "modernatx": "MRNA",
    "intercept pharmaceuticals": "ICPT",  # acquired 2023; historic data still in yfinance
    "biogen": "BIIB",
    "biogen inc": "BIIB",
    "merck": "MRK",
    "merck sharp dohme": "MRK",
    "pfizer": "PFE",
    "regeneron": "REGN",
    "vertex": "VRTX",
    "amgen": "AMGN",
    "gilead": "GILD",
    "bristol myers squibb": "BMY",
    "bristol-myers squibb": "BMY",
    "abbvie": "ABBV",
    "eli lilly": "LLY",
    "sanofi": "SNY",
    "novartis": "NVS",
    "astrazeneca": "AZN",
    "glaxosmithkline": "GSK",
    "gsk": "GSK",
    "johnson & johnson": "JNJ",
    "janssen biotech": "JNJ",
    "otsuka pharmaceutical": "OTSKY",
    "eisai": "ESALY",
    "ipsen": "IPSEY",
    "alkermes": "ALKS",
    "incyte": "INCY",
    "alnylam": "ALNY",
    "neurocrine biosciences": "NBIX",
    "ironwood pharmaceuticals": "IRWD",
    "alexion pharmaceuticals": "ALXN",
    "aquestive therapeutics": "AQST",
    "emergent": "EBS",
    "kala bio": "KALA",
    "axsome therapeutics": "AXSM",
    "argenx": "ARGX",
}


@dataclass
class StageResult:
    meeting_id: str
    meeting_date: str = ""
    calendar_ok: bool = False
    briefing_parsed: bool = False
    classified_2axis: str = ""           # "low" | "high" | ""
    drug_extracted: str = ""
    sponsor_resolved: str = ""
    ticker_mapped: str = ""
    car_pct: float | None = None
    final_stage: int = 0                  # 0..7
    notes: str = ""


def _ticker_for_sponsor(sponsor_name: str) -> str:
    if not sponsor_name:
        return ""
    s = sponsor_name.lower()
    for key, tick in SPONSOR_TICKER_MAP.items():
        if key in s:
            return tick
    return ""


def _car_around(ticker: str, meeting_iso: str, *, window_pre: int = 2, window_post: int = 1) -> float | None:
    """Daily-close abnormal-return proxy: return((T+post) / close(T-pre)) - market.

    Uses yfinance + SPY as market proxy. Returns None on data unavailable.
    """
    try:
        import yfinance as yf
    except ImportError:
        return None
    try:
        meeting_dt = date.fromisoformat(meeting_iso)
    except ValueError:
        return None
    start = (meeting_dt - timedelta(days=window_pre + 5)).isoformat()
    end = (meeting_dt + timedelta(days=window_post + 5)).isoformat()
    try:
        sym = yf.Ticker(ticker).history(start=start, end=end, auto_adjust=True)
        spy = yf.Ticker("SPY").history(start=start, end=end, auto_adjust=True)
    except Exception:
        return None
    if sym.empty or spy.empty:
        return None
    sym_close = sym["Close"]
    spy_close = spy["Close"]
    if len(sym_close) < 2 or len(spy_close) < 2:
        return None
    sym_ret = float(sym_close.iloc[-1] / sym_close.iloc[0] - 1)
    spy_ret = float(spy_close.iloc[-1] / spy_close.iloc[0] - 1)
    return round(100 * (sym_ret - spy_ret), 3)


def run_dryrun(n: int = 10) -> dict:
    """Score n meetings through 7 pipeline stages."""
    M.ensure_data_dir()
    cal = {r["meeting_id"]: r for r in M.read_jsonl("calendar")}

    bf = M.read_jsonl("briefing_fetch")
    parsed_by_meeting: dict[str, list[dict]] = {}
    for r in bf:
        if r.get("status") in ("parsed", "parsed_cached") and r.get("text_chars", 0) >= 5000:
            parsed_by_meeting.setdefault(r["meeting_id"], []).append(r)

    drugs_by_meeting: dict[str, list[dict]] = {}
    for r in M.read_jsonl("drug_sponsor"):
        if r.get("source") == "llm_extracted":
            drugs_by_meeting.setdefault(r["meeting_id"], []).append(r)

    # Oracle classifications: read cached responses
    from .oracle_pilot import ORACLE_RESPONSE_DIR
    oracle_labels: dict[str, dict[str, str]] = {}
    for cache in ORACLE_RESPONSE_DIR.glob("*.json"):
        name = cache.stem
        parts = name.split("__", 1)
        if len(parts) != 2:
            continue
        mid, _model_safe = parts
        try:
            data = json.loads(cache.read_text(encoding="utf-8"))
        except Exception:
            continue
        axes = data.get("axes", {})
        cd = axes.get("concern_density", "")
        if cd:
            oracle_labels.setdefault(mid, {})[_model_safe] = cd

    # Eligible meetings: have parsed briefing AND oracle classification AND drug extraction
    eligible_mids = [mid for mid in parsed_by_meeting if mid in oracle_labels and mid in drugs_by_meeting]
    sample_mids = eligible_mids[:n]
    if len(sample_mids) < n:
        # Fall back: top up with parsed+oracle even if no drug extracted
        topup = [mid for mid in parsed_by_meeting if mid in oracle_labels and mid not in sample_mids]
        sample_mids.extend(topup[: n - len(sample_mids)])
    sample_mids = sample_mids[:n]

    results: list[StageResult] = []
    for mid in sample_mids:
        sr = StageResult(meeting_id=mid)
        meeting = cal.get(mid)
        if meeting:
            sr.calendar_ok = True
            sr.meeting_date = meeting.get("meeting_date", "")
            sr.final_stage = 1
        if mid in parsed_by_meeting:
            sr.briefing_parsed = True
            sr.final_stage = 2
        # Oracle 2-axis collapse: majority vote across vendors
        if mid in oracle_labels:
            cd_list = list(oracle_labels[mid].values())
            twos = ["low" if c == "LOW" else "high" if c in ("MED", "HIGH") else "" for c in cd_list]
            twos = [t for t in twos if t]
            if twos:
                sr.classified_2axis = max(set(twos), key=twos.count)
                sr.final_stage = 3
        drugs = drugs_by_meeting.get(mid, [])
        if drugs:
            sr.drug_extracted = drugs[0].get("drug_name", "")
            sr.sponsor_resolved = drugs[0].get("sponsor_name", "")
            if sr.drug_extracted:
                sr.final_stage = 4
            if sr.sponsor_resolved:
                sr.final_stage = 5
            tick = _ticker_for_sponsor(sr.sponsor_resolved)
            if tick:
                sr.ticker_mapped = tick
                sr.final_stage = 6
                if sr.meeting_date:
                    car = _car_around(tick, sr.meeting_date)
                    if car is not None:
                        sr.car_pct = car
                        sr.final_stage = 7
        results.append(sr)

    summary = {
        "n": len(results),
        "by_stage": {f"stage_{s}_reached": sum(1 for r in results if r.final_stage >= s) for s in range(1, 8)},
        "fully_pass_7": sum(1 for r in results if r.final_stage == 7),
        "fully_pass_5": sum(1 for r in results if r.final_stage >= 5),
        "trigger2_pass_at_5": sum(1 for r in results if r.final_stage >= 5) >= 7,
        "trigger2_pass_at_7": sum(1 for r in results if r.final_stage == 7) >= 7,
        "details": [asdict(r) for r in results],
    }
    return summary


if __name__ == "__main__":
    print(json.dumps(run_dryrun(), indent=2, default=str))
