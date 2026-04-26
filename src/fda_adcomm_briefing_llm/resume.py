"""Resume entry point.

Usage:
    python -m fda_adcomm_briefing_llm.resume

Reads all manifests, prints status snapshot + next-action recommendation.
Resumability spec: see CLAUDE.md and audits/2026-04-27-project-fda-adcomm-phase0-plan.md section 5.
"""

from __future__ import annotations

import io
import json
import sys

from . import manifest as M

if sys.stdout.encoding and sys.stdout.encoding.lower() != "utf-8":
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding="utf-8", errors="replace")


def _phase_recommendation(state: dict, summary: dict) -> str:
    """One-line next-action based on global state + per-manifest progress."""
    if state.get("abandon_status") == "abandoned":
        return "ABANDONED — see ABANDONED.md"
    if state.get("abandon_status") == "frozen":
        return "FROZEN — see RESUMABLE.md"

    phase = state.get("phase", "Phase 0")
    day = state.get("day", 1)
    cal = summary.get("calendar", {})
    fetch = summary.get("briefing_fetch", {})
    parse = summary.get("briefing_parse", {})
    classify = summary.get("classify", {})
    timing = summary.get("timing_audit", {})
    kappa = summary.get("oracle_kappa", {})

    if not cal.get("exists"):
        return "Day 1-2: run fda_calendar.fetch_all() to populate manifest_calendar.jsonl"
    if cal.get("count", 0) < 100:
        return f"Day 2: calendar count={cal.get('count', 0)}<100 — continue calendar fetch"
    if not fetch.get("exists") or fetch.get("count", 0) < 50:
        return "Day 2-3: run briefing_fetch on calendar entries — target >=200/480 by Day 5"
    if not parse.get("exists") or parse.get("count", 0) < 50:
        return "Day 3-4: run briefing_parse on fetched PDFs"
    if not classify.get("exists") or classify.get("count", 0) < 30:
        return "Day 4-5: n=10 dry-run full-pipeline classification"
    if not timing.get("exists"):
        return "Day 5-6: timing_audit — briefing publish timestamp + LLM wall-clock measurement (Phase 0 trigger #6)"
    if not kappa.get("exists"):
        return "Day 6: 3-vendor n=20 oracle Fleiss kappa (Phase 0 trigger #3)"
    if phase == "Phase 0" and day >= 7:
        return "Day 7 EOD: evaluate 7 AND kill gate"
    return f"{phase} Day {day}: continue per phase0-plan §1"


def main() -> int:
    M.ensure_data_dir()
    state = M.init_global()
    summary = M.manifest_summary()
    rec = _phase_recommendation(state, summary)

    print("=== F1 - fda_adcomm_briefing_llm - resume ===")
    print(json.dumps({"global": state, "manifests": summary}, indent=2, default=str))
    print()
    print(f"NEXT ACTION: {rec}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
