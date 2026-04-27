"""n=20 oracle pilot for Fleiss kappa measurement (Phase 0 trigger #3, Day 6).

Purpose: pick 20 representative parsed briefings (mix of FDA-prepared +
sponsor, 2017-2024, drug + biologics ACs), then dispatch each through the
3-vendor ensemble (openrouter_wrapper.ENSEMBLE_MODELS_3V) with the same
4-axis prompt. Aggregate to compute Fleiss kappa across vendors.

4-axis schema (per phase0-plan §4 + reference-validation §1.3):
  - concern_density:    LOW / MED / HIGH       — overall concern level
  - safety_vs_efficacy: SAFETY / EFFICACY / BALANCED  — which dim drives concern
  - data_quality:       OK / FLAGGED / SEVERE  — Phase 3 design + endpoint quality
  - precedent:          NONE / WEAK / STRONG   — references to prior approval

Phase 0 fallback (per phase0-plan §4 trigger #3): if kappa < 0.6 on 4-axis,
collapse to 2-axis (concern_high vs concern_low) and re-measure.

Day 4: sample selection + schema definition + cost estimate.
Day 5-6: actual LLM dispatch + kappa computation.
"""

from __future__ import annotations

import hashlib
import json
import random
from collections import defaultdict
from pathlib import Path
from typing import Any

from . import manifest as M

REPO_ROOT = Path(__file__).resolve().parents[2]
ORACLE_SAMPLE_PATH = REPO_ROOT / "data" / "oracle_sample_n20.json"
ORACLE_RESPONSE_DIR = REPO_ROOT / "data" / "cache" / "oracle_responses"

AXIS_DEFINITIONS = {
    "concern_density": {
        "values": ["LOW", "MED", "HIGH"],
        "guide": (
            "Overall density of FDA staff concern in the briefing. "
            "LOW = mostly factual review with few hedging phrases; "
            "MED = some explicit concerns flagged but not pervasive; "
            "HIGH = repeated concern markers, hedging, and flagged limitations."
        ),
    },
    "safety_vs_efficacy": {
        "values": ["SAFETY", "EFFICACY", "BALANCED"],
        "guide": (
            "Which dimension drives most of the concern. "
            "SAFETY = adverse events / mortality / toxicity dominate; "
            "EFFICACY = primary/secondary endpoint shortfalls dominate; "
            "BALANCED = both at roughly equal weight."
        ),
    },
    "data_quality": {
        "values": ["OK", "FLAGGED", "SEVERE"],
        "guide": (
            "Phase 3 trial design + statistical analysis + endpoint quality. "
            "OK = standard design accepted; "
            "FLAGGED = noted concerns about sample size / interim / missing data; "
            "SEVERE = post-hoc analysis / single-arm / non-prespecified."
        ),
    },
    "precedent": {
        "values": ["NONE", "WEAK", "STRONG"],
        "guide": (
            "References to prior approvals or comparator therapies. "
            "NONE = no precedent cited; "
            "WEAK = mentioned but not load-bearing; "
            "STRONG = relied on heavily for benchmarking."
        ),
    },
}


def _load_briefings() -> list[dict]:
    return [r for r in M.read_jsonl("briefing_fetch") if r.get("status") in ("parsed", "parsed_cached")]


def select_oracle_sample(seed: int = 42, n: int = 20) -> list[dict]:
    """Stratified sample: spread across role (fda_prepared / sponsor / joint),
    year, and AC slug. Deterministic given seed."""
    parsed = _load_briefings()
    if not parsed:
        return []
    # Bucket by (role, year_bucket).
    by_strat: dict[tuple[str, str], list[dict]] = defaultdict(list)
    for r in parsed:
        role = r.get("role", "unknown")
        # year derived from meeting_id slug prefix YYYY-MM-DD
        mid = r.get("meeting_id", "")
        year = mid[:4] if mid[:4].isdigit() else "unknown"
        year_bucket = (
            "2017-2019" if year in ("2017", "2018", "2019")
            else "2020-2022" if year in ("2020", "2021", "2022")
            else "2023-2026" if year in ("2023", "2024", "2025", "2026")
            else "other"
        )
        by_strat[(role, year_bucket)].append(r)

    rng = random.Random(seed)
    out: list[dict] = []
    # Round-robin pick from each stratum until we have n.
    keys = sorted(by_strat.keys())
    while len(out) < n and any(by_strat[k] for k in keys):
        for k in keys:
            if not by_strat[k]:
                continue
            idx = rng.randrange(len(by_strat[k]))
            out.append(by_strat[k].pop(idx))
            if len(out) >= n:
                break
    return out


def write_sample(records: list[dict], path: Path = ORACLE_SAMPLE_PATH) -> None:
    payload = {
        "n": len(records),
        "schema_version": "v1",
        "axis_definitions": AXIS_DEFINITIONS,
        # Day 5 model swap (cost): Opus 4.7 -> Sonnet 4.6 / Llama / Gemma.
        # 3-vendor diversity per Gate E (Anthropic + Meta + Google).
        "ensemble_models": [
            "anthropic/claude-sonnet-4-6",
            "meta-llama/llama-3.3-70b-instruct",
            "google/gemma-2-27b-it",
        ],
        "records": [
            {
                "meeting_id": r["meeting_id"],
                "role": r.get("role"),
                "pdf_url": r.get("pdf_url"),
                "parsed_path": r.get("parsed_path"),
                "text_chars": r.get("text_chars", 0),
            }
            for r in records
        ],
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")


def build_oracle_prompt(parsed_text: str, *, max_text_chars: int = 60_000) -> str:
    """Single-shot 4-axis classification prompt for one briefing."""
    text = parsed_text[:max_text_chars]
    axes = json.dumps(AXIS_DEFINITIONS, indent=2)
    return (
        "You are an FDA Advisory Committee briefing-document classifier.\n"
        "Task: classify the following briefing on 4 axes. Output JSON only.\n\n"
        "AXES:\n" + axes + "\n\n"
        "Output schema (JSON):\n"
        '{"concern_density": "<LOW|MED|HIGH>", '
        '"safety_vs_efficacy": "<SAFETY|EFFICACY|BALANCED>", '
        '"data_quality": "<OK|FLAGGED|SEVERE>", '
        '"precedent": "<NONE|WEAK|STRONG>", '
        '"justification": "<one sentence>"}\n\n'
        "BRIEFING TEXT (first 60k chars):\n"
        "<<<\n" + text + "\n>>>\n"
        "JSON output only:"
    )


def estimate_cost(n: int = 20) -> dict[str, Any]:
    """Rough OpenRouter cost: assume 60K input + 200 output tokens per call,
    3 vendors. Per-vendor pricing approximate."""
    per_call_in_tokens = 60_000 / 4  # ~15K tokens
    per_call_out_tokens = 200
    pricing = {
        "anthropic/claude-sonnet-4-6": {"in": 0.003, "out": 0.015},
        "meta-llama/llama-3.3-70b-instruct": {"in": 0.00012, "out": 0.0003},
        "google/gemma-2-27b-it": {"in": 0.00027, "out": 0.00027},
    }
    out: dict[str, Any] = {"n": n, "by_model": {}, "total_usd": 0.0}
    for m, p in pricing.items():
        cost_per_call = (per_call_in_tokens / 1000) * p["in"] + (per_call_out_tokens / 1000) * p["out"]
        total = cost_per_call * n
        out["by_model"][m] = round(total, 3)
        out["total_usd"] += total
    out["total_usd"] = round(out["total_usd"], 3)
    return out


def setup() -> dict:
    """Day 4 setup entry: select sample, write to disk, return cost estimate."""
    sample = select_oracle_sample()
    write_sample(sample)
    cost = estimate_cost()
    return {
        "sample_size": len(sample),
        "sample_path": str(ORACLE_SAMPLE_PATH),
        "cost_estimate_usd": cost,
        "phase0_cap_remaining_usd": 7.0 - cost["total_usd"],
    }


if __name__ == "__main__":
    print(json.dumps(setup(), indent=2, default=str))
