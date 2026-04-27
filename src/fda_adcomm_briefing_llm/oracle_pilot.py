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


def _parse_axis_response(content: str) -> dict[str, str]:
    """Parse model output into 4-axis label dict. Returns {} on parse error."""
    s = content.strip()
    if s.startswith("```"):
        s = s.split("```", 2)[1]
        if s.startswith("json"):
            s = s[4:]
        s = s.strip().rstrip("`").strip()
    try:
        parsed = json.loads(s)
    except (json.JSONDecodeError, ValueError):
        return {}
    return {k: parsed.get(k, "") for k in AXIS_DEFINITIONS.keys()}


def dispatch(client, sample_path: Path = ORACLE_SAMPLE_PATH) -> dict[str, Any]:
    """Day 6 dispatch: send each sample briefing through all 3 vendors.

    Writes per-call response cache to data/cache/oracle_responses/<meeting>__<model>.json
    Returns aggregate label tensor: { meeting_id: { model: { axis: value }}}
    """
    payload = json.loads(Path(sample_path).read_text(encoding="utf-8"))
    models = payload["ensemble_models"]
    records = payload["records"]
    ORACLE_RESPONSE_DIR.mkdir(parents=True, exist_ok=True)

    labels: dict[str, dict[str, dict[str, str]]] = {}
    total_cost = 0.0
    skipped = 0
    for r in records:
        mid = r["meeting_id"]
        parsed_path = r.get("parsed_path")
        if not parsed_path or not Path(parsed_path).exists():
            skipped += 1
            continue
        text = Path(parsed_path).read_text(encoding="utf-8", errors="ignore")
        prompt = build_oracle_prompt(text)
        labels[mid] = {}
        for model in models:
            cache_key = f"{mid}__{model.replace('/', '_')}.json"
            cache_path = ORACLE_RESPONSE_DIR / cache_key
            if cache_path.exists() and cache_path.stat().st_size > 0:
                try:
                    cached = json.loads(cache_path.read_text(encoding="utf-8"))
                    labels[mid][model] = cached.get("axes", {})
                    continue
                except (json.JSONDecodeError, ValueError):
                    pass
            try:
                resp = client.complete(model=model, prompt=prompt, max_tokens=300, temperature=0.0)
            except Exception as e:
                cache_path.write_text(json.dumps({"error": str(e)[:200]}), encoding="utf-8")
                labels[mid][model] = {}
                continue
            content = resp.get("choices", [{}])[0].get("message", {}).get("content", "")
            cost = float(resp.get("usage", {}).get("cost", 0))
            total_cost += cost
            axes = _parse_axis_response(content)
            cache_path.write_text(
                json.dumps({"axes": axes, "raw": content, "cost": cost}, ensure_ascii=False),
                encoding="utf-8",
            )
            labels[mid][model] = axes
    return {
        "n_meetings_labeled": len(labels),
        "n_skipped": skipped,
        "models": models,
        "total_cost_usd": round(total_cost, 4),
        "labels": labels,
    }


def fleiss_kappa(labels: dict[str, dict[str, dict[str, str]]], axis: str) -> float:
    """Compute Fleiss kappa across raters (models) for a single axis."""
    items = []
    for mid, by_model in labels.items():
        rater_labels = [by_model.get(m, {}).get(axis, "") for m in by_model.keys()]
        rater_labels = [v for v in rater_labels if v]
        if len(rater_labels) >= 2:
            items.append(rater_labels)
    if not items:
        return 0.0
    categories = sorted({v for it in items for v in it})
    n = len(items)
    n_raters = len(items[0])
    if n_raters < 2:
        return 0.0
    P_e_terms = []
    for c in categories:
        col = sum(it.count(c) for it in items) / (n * n_raters)
        P_e_terms.append(col * col)
    P_e = sum(P_e_terms)
    P_i_list = []
    for it in items:
        score = sum(it.count(c) ** 2 for c in categories)
        P_i = (score - n_raters) / (n_raters * (n_raters - 1))
        P_i_list.append(P_i)
    P_bar = sum(P_i_list) / n
    if P_e >= 1.0:
        return 1.0
    return (P_bar - P_e) / (1 - P_e)


def run_dispatch_and_kappa(client) -> dict[str, Any]:
    """Day 6 entry: dispatch + compute kappa per axis + write manifest."""
    res = dispatch(client)
    kappas = {axis: fleiss_kappa(res["labels"], axis) for axis in AXIS_DEFINITIONS.keys()}
    aggregate = sum(kappas.values()) / len(kappas) if kappas else 0.0
    payload = {
        "n_labeled": res["n_meetings_labeled"],
        "models": res["models"],
        "total_cost_usd": res["total_cost_usd"],
        "kappa_per_axis": kappas,
        "kappa_aggregate": round(aggregate, 4),
        "trigger3_pass_4axis": aggregate >= 0.6,
    }
    M.write_oracle_kappa(payload)
    return payload


# ----------------------------------------------------------------------------
# Phase 1 Day 8-9 — full-sample 2-axis dispatch (binary concern_density)
# ----------------------------------------------------------------------------

PHASE1_FULL_DIR = Path(__file__).resolve().parents[2] / "data" / "cache" / "phase1_full_responses"

PHASE1_PROMPT = (
    "You are an FDA Advisory Committee briefing-document classifier.\n"
    "Task: classify the overall concern density of the briefing as ONE label.\n"
    "Return strict JSON only. No commentary.\n\n"
    'LABEL "low": briefing is mostly factual, hedging phrases rare, no major flagged limitations.\n'
    'LABEL "high": briefing contains repeated concern markers, hedging, flagged endpoint shortfalls or safety signals.\n\n'
    'Output schema: {"concern": "<low|high>", "evidence": "<one sentence quote>"}\n\n'
    "BRIEFING TEXT (first 60k chars):\n"
    "<<<\n{text}\n>>>\n\n"
    "JSON:"
)


def _phase1_parse(content: str) -> str:
    """Return 'low' / 'high' / '' from model JSON output."""
    s = content.strip()
    if s.startswith("```"):
        s = s.split("```", 2)[1]
        if s.startswith("json"):
            s = s[4:]
        s = s.strip().rstrip("`").strip()
    try:
        parsed = json.loads(s)
    except (json.JSONDecodeError, ValueError):
        return ""
    v = str(parsed.get("concern", "")).lower().strip()
    if v in ("low", "high"):
        return v
    return ""


def phase1_full_dispatch(client, *, models: tuple[str, ...] = (
    "anthropic/claude-sonnet-4-6",
    "meta-llama/llama-3.3-70b-instruct",
    "google/gemma-2-27b-it",
), max_briefings: int | None = None, max_text_chars: int = 60_000) -> dict[str, Any]:
    """Phase 1 Day 8: dispatch 2-axis prompt across full parsed corpus.

    Idempotent — caches per-call response to PHASE1_FULL_DIR.
    """
    PHASE1_FULL_DIR.mkdir(parents=True, exist_ok=True)
    bf = M.read_jsonl("briefing_fetch")
    parsed = [r for r in bf if r.get("status") in ("parsed", "parsed_cached") and r.get("text_chars", 0) >= 5000]
    if max_briefings is not None:
        parsed = parsed[:max_briefings]

    total_cost = 0.0
    labels: dict[str, dict[str, str]] = {}
    n_labeled = 0
    n_skipped = 0

    for r in parsed:
        mid = r["meeting_id"]
        # Stable per-briefing key — meeting_id alone is not unique because
        # multiple briefings can share the same meeting. Append role + url-hash.
        import hashlib
        url_hash = hashlib.sha1(r["pdf_url"].encode("utf-8")).hexdigest()[:10]
        bkey = f"{mid}__{r.get('role','unknown')}__{url_hash}"
        labels[bkey] = {}
        text_path = r.get("parsed_path")
        if not text_path or not Path(text_path).exists():
            n_skipped += 1
            continue
        text = Path(text_path).read_text(encoding="utf-8", errors="ignore")[:max_text_chars]
        prompt = PHASE1_PROMPT.replace("{text}", text)

        for model in models:
            cache_key = f"{bkey}__{model.replace('/', '_')}.json"
            cache_path = PHASE1_FULL_DIR / cache_key
            if cache_path.exists() and cache_path.stat().st_size > 0:
                try:
                    cached = json.loads(cache_path.read_text(encoding="utf-8"))
                    label = cached.get("label", "")
                    if label:
                        labels[bkey][model] = label
                        continue
                except (json.JSONDecodeError, ValueError):
                    pass
            try:
                resp = client.complete(model=model, prompt=prompt, max_tokens=120, temperature=0.0)
            except Exception as e:
                cache_path.write_text(json.dumps({"error": str(e)[:200]}), encoding="utf-8")
                continue
            content = resp.get("choices", [{}])[0].get("message", {}).get("content", "")
            cost = float(resp.get("usage", {}).get("cost", 0))
            total_cost += cost
            label = _phase1_parse(content)
            cache_path.write_text(json.dumps({"label": label, "raw": content, "cost": cost}), encoding="utf-8")
            if label:
                labels[bkey][model] = label

        if labels[bkey]:
            n_labeled += 1

    return {
        "n_briefings": len(parsed),
        "n_labeled": n_labeled,
        "n_skipped": n_skipped,
        "total_cost_usd": round(total_cost, 4),
        "labels": labels,
    }


def phase1_majority_vote(labels: dict[str, dict[str, str]]) -> dict[str, str]:
    """Per-briefing majority vote of 3-vendor labels."""
    out: dict[str, str] = {}
    for bkey, by_model in labels.items():
        votes = list(by_model.values())
        if not votes:
            continue
        out[bkey] = max(set(votes), key=votes.count)
    return out


def phase1_replication_check(labels: dict[str, dict[str, str]]) -> dict[str, Any]:
    """Cross-LLM replication: for each briefing, count how many vendors agree
    with the majority. trigger #3 PASS if >=2/3 agreement on >=80% of briefings."""
    matched = 0
    total = 0
    for bkey, by_model in labels.items():
        if len(by_model) < 2:
            continue
        votes = list(by_model.values())
        majority = max(set(votes), key=votes.count)
        agree = sum(1 for v in votes if v == majority)
        if agree >= 2:
            matched += 1
        total += 1
    rate = matched / total if total else 0.0
    return {
        "n_briefings_with_3vendors": total,
        "n_with_majority_2of3": matched,
        "rate": round(rate, 4),
        "trigger3_pass_at_80pct": rate >= 0.80,
    }


if __name__ == "__main__":
    print(json.dumps(setup(), indent=2, default=str))
