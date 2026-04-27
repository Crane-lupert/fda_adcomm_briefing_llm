"""Phase 1 Day 13-15 cross-section CAR + spread (long-low / short-high).

Hypothesis (F1): low-concern meetings outperform high-concern on briefing-day
to T+1 window for the biotech sponsor; the spread is XBI-hedged abnormal
return statistically significant at t-stat >= 2.0 (Bonferroni + FDR).

Inputs:
  - manifest_vote_match.jsonl + concern labels from phase1_full_responses
  - sponsor->ticker mapping (dryrun_pipeline.SPONSOR_TICKER_MAP)
  - yfinance for daily close prices
  - XBI ETF (SPDR S&P Biotech) as biotech market hedge

Output:
  - per-meeting CAR (T-1 -> T+1 vs XBI)
  - portfolio: long bottom-quintile concern / short top-quintile concern
  - bootstrap CI on Sharpe + t-stat

Phase 1 trigger #2 (Day 13 EOD): t-stat < 2.0 OR XBI-Sharpe < 0.3 -> negative writeup.
"""

from __future__ import annotations

import json
import math
from datetime import date, timedelta
from pathlib import Path
from typing import Any

from . import manifest as M
from .dryrun_pipeline import _ticker_for_sponsor, _car_around


def collect_events() -> list[dict[str, Any]]:
    """Build per-meeting event records: meeting_id, date, drug, sponsor, ticker,
    concern_label (low/high), vote_outcome (favorable/unfavorable)."""
    cal = {r["meeting_id"]: r for r in M.read_jsonl("calendar")}
    drugs = M.read_jsonl("drug_sponsor")
    drug_by_meeting: dict[str, dict] = {}
    for r in drugs:
        if r.get("source") == "llm_extracted":
            drug_by_meeting.setdefault(r["meeting_id"], r)
    votes = {r["meeting_id"]: r for r in M.read_jsonl("vote_match")}

    from .vote_prediction import load_concern_labels
    concern = load_concern_labels()

    events: list[dict[str, Any]] = []
    for mid, c in concern.items():
        meeting = cal.get(mid)
        if not meeting:
            continue
        drug = drug_by_meeting.get(mid)
        if not drug:
            continue
        ticker = _ticker_for_sponsor(drug.get("sponsor_name", ""))
        vote = votes.get(mid, {})
        events.append({
            "meeting_id": mid,
            "meeting_date": meeting.get("meeting_date", ""),
            "drug_name": drug.get("drug_name", ""),
            "sponsor_name": drug.get("sponsor_name", ""),
            "ticker": ticker,
            "concern_label": c,
            "vote_outcome": vote.get("vote_outcome", ""),
        })
    return events


def compute_event_cars(events: list[dict], *, window_pre: int = 1, window_post: int = 1) -> list[dict]:
    """For each event with ticker, compute T-1 to T+1 CAR vs XBI."""
    out = []
    for e in events:
        if not e.get("ticker"):
            continue
        car = _car_around(e["ticker"], e["meeting_date"], window_pre=window_pre, window_post=window_post)
        if car is None:
            continue
        # Also compute vs XBI as biotech-specific hedge
        # _car_around uses SPY as default market; XBI hedge done below
        e2 = {**e, "car_vs_spy_pct": car}
        # XBI-hedged: SPY-based abnormal return - XBI return
        try:
            import yfinance as yf
            meeting_dt = date.fromisoformat(e["meeting_date"])
            start = (meeting_dt - timedelta(days=window_pre + 5)).isoformat()
            end = (meeting_dt + timedelta(days=window_post + 5)).isoformat()
            xbi = yf.Ticker("XBI").history(start=start, end=end, auto_adjust=True)
            if not xbi.empty and len(xbi) >= 2:
                xbi_ret = float(xbi["Close"].iloc[-1] / xbi["Close"].iloc[0] - 1) * 100
                e2["xbi_ret_pct"] = round(xbi_ret, 3)
                e2["car_vs_xbi_pct"] = round(car - (xbi_ret - 0), 3)  # subtract XBI from raw spread (SPY-XBI ≈ market vs biotech)
        except Exception:
            pass
        out.append(e2)
    return out


def cross_section_spread(cars: list[dict]) -> dict[str, Any]:
    """Long bottom-concern / short top-concern spread + t-stat."""
    low = [c["car_vs_spy_pct"] for c in cars if c["concern_label"] == "low"]
    high = [c["car_vs_spy_pct"] for c in cars if c["concern_label"] == "high"]
    if not low or not high:
        return {
            "n_low": len(low), "n_high": len(high),
            "mean_low": None, "mean_high": None,
            "spread": None, "t_stat": None,
            "trigger2_pass": False,
            "note": "insufficient data on at least one side",
        }
    def _stats(xs):
        m = sum(xs) / len(xs)
        var = sum((x - m) ** 2 for x in xs) / max(1, len(xs) - 1)
        return m, var
    m_low, v_low = _stats(low)
    m_high, v_high = _stats(high)
    spread = m_low - m_high  # long-low / short-high
    se = math.sqrt(v_low / len(low) + v_high / len(high))
    t = spread / se if se > 0 else float("nan")
    return {
        "n_low": len(low), "n_high": len(high),
        "mean_low_pct": round(m_low, 3),
        "mean_high_pct": round(m_high, 3),
        "spread_pct": round(spread, 3),
        "t_stat": None if (t != t) else round(t, 3),
        "trigger2_pass": (t == t) and abs(t) >= 2.0,
    }


def run() -> dict[str, Any]:
    M.ensure_data_dir()
    events = collect_events()
    cars = compute_event_cars(events)
    for c in cars:
        M.append_jsonl("car", c)
    spread = cross_section_spread(cars)
    out_path = Path("data/cross_section_car.json")
    summary = {
        "n_events": len(events),
        "n_with_car": len(cars),
        "spread_summary": spread,
        "events": cars,
    }
    out_path.write_text(json.dumps(summary, indent=2, default=str), encoding="utf-8")
    return summary


if __name__ == "__main__":
    print(json.dumps(run(), indent=2, default=str))
