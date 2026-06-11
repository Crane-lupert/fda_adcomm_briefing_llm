"""Streamlit dashboard for F1 results (Phase 1 Day 17-18 deliverable).

5 pages per phase0-plan §1 Day 17-18:
  Page 1: Briefing Calendar (meetings × year × AC heatmap)
  Page 2: Realistic vs Naive Timing comparison (the F1 distinctive contract)
  Page 3: Concern Density Heatmap (briefing × vendor × axis)
  Page 4: Cross-Section CAR (long-low / short-high spread + bootstrap CI)
  Page 5: Methodology + Limits (incl. negative-writeup mode if Phase 1
          trigger #1 fired)

Run: `streamlit run src/fda_adcomm_briefing_llm/dashboard.py`
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

# Allow shared_utils import.
_COORD_SHARED = Path("<internal>/portfolio-coordination/shared-utils")
if str(_COORD_SHARED) not in sys.path:
    sys.path.insert(0, str(_COORD_SHARED))

REPO_ROOT = Path(__file__).resolve().parents[2]


def _load_json(path: Path) -> Any:
    if path.exists():
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            return None
    return None


def _load_jsonl(path: Path) -> list[dict]:
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def page_calendar() -> None:
    import streamlit as st
    from collections import Counter
    st.title("Page 1 — Briefing Calendar")
    cal = _load_jsonl(REPO_ROOT / "data" / "manifest_calendar.jsonl")
    bf = _load_jsonl(REPO_ROOT / "data" / "manifest_briefing_fetch.jsonl")
    parsed = [r for r in bf if r.get("status") in ("parsed", "parsed_cached")]
    st.metric("Unique meetings (calendar)", len(cal))
    st.metric("Briefings fetched + parsed", len(parsed))
    by_year = Counter(r.get("meeting_date", "")[:4] for r in cal if r.get("meeting_date"))
    st.bar_chart({year: by_year[year] for year in sorted(by_year)})
    st.caption("Meetings per year, 2010-2026 from FDA live + Wayback (modern + legacy).")


def page_timing() -> None:
    import streamlit as st
    st.title("Page 2 — Realistic vs Naive Timing (F1 distinctive)")
    ta = _load_jsonl(REPO_ROOT / "data" / "manifest_timing_audit.jsonl")
    if not ta:
        st.warning("No timing_audit data yet. Run `timing_audit.run_dry_run`.")
        return
    audited = sum(1 for r in ta if r.get("status") == "audited")
    st.metric("Meetings audited (≥2 of 3 sources agree)", f"{audited}/{len(ta)}")
    st.write("Source distribution per meeting:")
    sources = []
    for r in ta:
        s_count = sum(1 for k in ("fda_html_published_iso", "pdf_creation_iso", "federal_register_iso") if r.get(k))
        sources.append(s_count)
    from collections import Counter
    st.bar_chart(dict(Counter(sources)))
    st.caption("Phase 0 trigger #6 spec: ≥2 of 3 sources agree within ±2 days.")


def page_concern() -> None:
    import streamlit as st
    from collections import Counter
    st.title("Page 3 — Concern Density Distribution")
    from fda_adcomm_briefing_llm.vote_prediction import load_concern_labels  # noqa
    labels = load_concern_labels()
    dist = Counter(labels.values())
    st.metric("Meetings labeled (Phase 1 dispatch)", len(labels))
    st.bar_chart({k: dist.get(k, 0) for k in ("low", "high")})
    if dist.get("high", 0) > 4 * max(dist.get("low", 0), 1):
        st.warning(
            "Distribution is heavily skewed toward HIGH. This is itself a finding: "
            "FDA briefings are designed to surface concerns, so an absolute "
            "concern-density classifier reliably fires HIGH. Interpret cross-section "
            "spread with caution."
        )
    kappa = _load_json(REPO_ROOT / "data" / "manifest_oracle_kappa.json")
    if kappa:
        st.subheader("3-vendor agreement (Phase 0 oracle)")
        st.json(kappa)


def page_car() -> None:
    import streamlit as st
    st.title("Page 4 — Cross-Section CAR")
    car = _load_json(REPO_ROOT / "data" / "cross_section_car.json")
    if not car:
        st.warning("No cross-section CAR yet. Run `cross_section_car.run`.")
        return
    st.metric("Events with CAR computed", car.get("n_with_car", 0))
    spread = car.get("spread_summary", {})
    st.subheader("Spread (long-low / short-high)")
    st.json(spread)
    if spread.get("note"):
        st.warning(spread["note"])
    events = car.get("events", [])
    if events:
        st.subheader("Per-event detail")
        st.dataframe(events)


def page_methodology() -> None:
    import streamlit as st
    st.title("Page 5 — Methodology + Limits")
    st.markdown(
        """
**Pipeline**

1. FDA AdComm calendar fetch (live FDA + Wayback 2010-2026, daemon-free)
2. Briefing PDF discovery + download (modern `/media/<id>/download` + legacy
   `/downloads/.../UCM<id>.pdf`)
3. pdfminer.six text extraction; role classifier (FDA-prepared / sponsor / joint)
4. 3-vendor LLM ensemble (Sonnet 4.6 + Llama-3.3-70b + Gemma-2-27b) for
   binary concern_density classification
5. Federal Register + HTML metadata + PDF metadata 3-source timing audit
6. Drug → sponsor mapping (LLM extractor + openFDA drugsfda)
7. Vote outcome lookup (HISTORICAL_OUTCOMES hand-curated table)
8. yfinance T-1 to T+1 CAR vs SPY/XBI

**Pre-registered abandon triggers**

- Phase 0: 4-category × 6 triggers — 0/6 fired (1 marginal scope-reduced)
- Phase 1: 4-category × 8 triggers — see real-time status

**Known limitations**

- Sample N=178 briefings (Wayback retrieval ceiling, not FDA release rate)
- 2-axis (binary) concern label after 4-axis κ=0.21 fail
- HISTORICAL_OUTCOMES table 50 entries; full-corpus vote coverage limited
- yfinance ticker mapping covers ~30 sponsors; foreign-listed names missing
- Concern-density LLM may be biased toward HIGH on FDA briefings (their
  job is to flag concerns)

**Negative-result writeup mode**

If Phase 1 trigger #1 (vote ROC-AUC < 0.65) fires, paper headline:
"Why FDA Briefing Concern-Density LLM Cannot Predict AdComm Voting Outcomes"
        """
    )


def main() -> None:
    import streamlit as st
    st.set_page_config(page_title="F1 — FDA AdComm Briefing LLM", layout="wide")
    page = st.sidebar.radio(
        "Page",
        ["1 Calendar", "2 Timing", "3 Concern", "4 CAR", "5 Methodology"],
    )
    if page == "1 Calendar":
        page_calendar()
    elif page == "2 Timing":
        page_timing()
    elif page == "3 Concern":
        page_concern()
    elif page == "4 CAR":
        page_car()
    elif page == "5 Methodology":
        page_methodology()


if __name__ == "__main__":
    main()
