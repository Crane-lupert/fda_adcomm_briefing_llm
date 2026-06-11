"""Manifest schemas + atomic read/write helpers.

10 manifests track resumable progress across the F1 pipeline:
  global / calendar / briefing_fetch / briefing_parse / classify /
  vote_match / drug_sponsor / car / timing_audit / oracle_kappa
"""

from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable

# Allow shared_utils import without packaging the coord repo.
_COORD_SHARED = Path("<internal>/portfolio-coordination/shared-utils")
if str(_COORD_SHARED) not in sys.path:
    sys.path.insert(0, str(_COORD_SHARED))

from shared_utils.atomic_io import atomic_write_json, atomic_write_text  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = REPO_ROOT / "data"

MANIFESTS = {
    "global": DATA_DIR / "manifest_global.json",
    "calendar": DATA_DIR / "manifest_calendar.jsonl",
    "briefing_fetch": DATA_DIR / "manifest_briefing_fetch.jsonl",
    "briefing_parse": DATA_DIR / "manifest_briefing_parse.jsonl",
    "classify": DATA_DIR / "manifest_classify.jsonl",
    "vote_match": DATA_DIR / "manifest_vote_match.jsonl",
    "drug_sponsor": DATA_DIR / "manifest_drug_sponsor.jsonl",
    "car": DATA_DIR / "manifest_car.jsonl",
    "timing_audit": DATA_DIR / "manifest_timing_audit.jsonl",
    "oracle_kappa": DATA_DIR / "manifest_oracle_kappa.json",
}


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def init_global(phase: str = "Phase 0", day: int = 1) -> dict:
    """Initialize manifest_global.json if absent. Idempotent."""
    p = MANIFESTS["global"]
    if p.exists():
        return json.loads(p.read_text(encoding="utf-8"))
    state = {
        "project": "fda_adcomm_briefing_llm",
        "phase": phase,
        "day": day,
        "started_at": _now_iso(),
        "last_synced": _now_iso(),
        "current_task": "Day 1 init",
        "abandon_status": "active",
        "spend_usd_phase0_cap": 7.0,
        "spend_usd_total_cap": 25.0,
        "abandon_triggers_phase0": 6,
        "abandon_triggers_phase1": 8,
        "daemon_free": True,
        "gate_F_verified": True,
    }
    atomic_write_json(p, state)
    return state


def update_global(**kwargs: Any) -> dict:
    """Read-modify-write manifest_global.json. last_synced auto-bumped."""
    p = MANIFESTS["global"]
    state = json.loads(p.read_text(encoding="utf-8")) if p.exists() else init_global()
    state.update(kwargs)
    state["last_synced"] = _now_iso()
    atomic_write_json(p, state)
    return state


def append_jsonl(name: str, record: dict) -> None:
    """Append one JSONL record to manifest_<name>.jsonl atomically.

    Uses tmp-rename of the entire file so concurrent appenders never see
    half-written lines. Sufficient for batch sizes 20-100; if scale grows
    beyond that, switch to a FileLock+open('a') pattern.
    """
    if name not in MANIFESTS:
        raise KeyError(f"Unknown manifest: {name}")
    p = MANIFESTS[name]
    p.parent.mkdir(parents=True, exist_ok=True)
    record = {**record, "_ts": _now_iso()}
    existing = p.read_text(encoding="utf-8") if p.exists() else ""
    new_content = existing + json.dumps(record, ensure_ascii=False, default=str) + "\n"
    atomic_write_text(p, new_content)


def read_jsonl(name: str) -> list[dict]:
    p = MANIFESTS[name]
    if not p.exists():
        return []
    return [json.loads(line) for line in p.read_text(encoding="utf-8").splitlines() if line.strip()]


def write_oracle_kappa(payload: dict) -> None:
    atomic_write_json(MANIFESTS["oracle_kappa"], payload)


def manifest_summary() -> dict:
    """Fast snapshot of every manifest's record count + last entry timestamp."""
    summary: dict[str, Any] = {"_summary_at": _now_iso()}
    for name, path in MANIFESTS.items():
        if not path.exists():
            summary[name] = {"exists": False}
            continue
        if path.suffix == ".jsonl":
            records = read_jsonl(name)
            last = records[-1].get("_ts") if records else None
            summary[name] = {"exists": True, "count": len(records), "last_ts": last}
        else:
            summary[name] = {
                "exists": True,
                "size_bytes": path.stat().st_size,
            }
    return summary


def ensure_data_dir() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)


def iter_undone(name: str, key: str = "status", done_values: Iterable[str] = ("ok", "done", "skipped")) -> list[dict]:
    """Return records whose `status` is not in done_values."""
    done_set = set(done_values)
    return [r for r in read_jsonl(name) if r.get(key) not in done_set]


if __name__ == "__main__":
    ensure_data_dir()
    init_global()
    import json as _j
    print(_j.dumps(manifest_summary(), indent=2, default=str))
