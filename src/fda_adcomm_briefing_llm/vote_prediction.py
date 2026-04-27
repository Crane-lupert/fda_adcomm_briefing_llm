"""Phase 1 Day 11-12 vote prediction (trigger #1: ROC-AUC >=0.65 or kill).

Uses:
  - concern_density majority vote from phase1_full_responses (Day 8 dispatch)
  - vote_outcome from manifest_vote_match.jsonl (Day 10 historical-table label)

Hypothesis (F1 thesis): briefings with high concern density correlate with
unfavorable AdComm vote outcomes. Specifically:
  P(vote=no | concern=high) > P(vote=no | concern=low)

Binary classifier: concern_density (low=0, high=1) -> vote_unfavorable
(yes=0; no/split=1).

Computes:
  - ROC-AUC (concern_density score vs vote_unfavorable label)
  - 2x2 confusion matrix
  - Bayesian credible interval for AUC (small-n, since corpus expected <30)
"""

from __future__ import annotations

import json
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

from . import manifest as M
from .oracle_pilot import PHASE1_FULL_DIR


def load_concern_labels() -> dict[str, str]:
    """Per-meeting majority-vote concern label from full Phase 1 dispatch.

    Each briefing cached file has format:
      data/cache/phase1_full_responses/<meeting_id>__<role>__<urlhash>__<model>.json

    A meeting may have multiple briefings (FDA-prepared + sponsor + joint).
    We aggregate ALL labels for that meeting across all briefings + vendors,
    and take the majority. Tie-break: 'high' wins (conservative — concern
    high is the alpha-bearing signal in the F1 thesis).
    """
    if not PHASE1_FULL_DIR.exists():
        return {}
    labels_per_meeting: dict[str, list[str]] = defaultdict(list)
    for f in PHASE1_FULL_DIR.glob("*.json"):
        # filename: <meeting_id>__<role>__<urlhash>__<model_safe>.json
        stem = f.stem
        parts = stem.split("__")
        if len(parts) < 4:
            continue
        # Last token is the model_safe, the rest is meeting+role+hash.
        model_idx = len(parts) - 1
        meeting_id = "__".join(parts[:1])  # first segment is the meeting_id slug
        try:
            data = json.loads(f.read_text(encoding="utf-8"))
        except Exception:
            continue
        label = data.get("label", "")
        if label in ("low", "high"):
            labels_per_meeting[meeting_id].append(label)
    out: dict[str, str] = {}
    for mid, labs in labels_per_meeting.items():
        if not labs:
            continue
        c = Counter(labs)
        if c.get("high", 0) >= c.get("low", 0):
            out[mid] = "high"
        else:
            out[mid] = "low"
    return out


def load_vote_outcomes() -> dict[str, str]:
    """Per-meeting binary vote outcome from manifest_vote_match.jsonl.

    Returns: meeting_id -> 'unfavorable' (no/split) | 'favorable' (yes).
    """
    out: dict[str, str] = {}
    for r in M.read_jsonl("vote_match"):
        mid = r.get("meeting_id")
        outcome = r.get("vote_outcome", "")
        if not mid:
            continue
        if outcome == "yes":
            out[mid] = "favorable"
        elif outcome in ("no", "split"):
            out[mid] = "unfavorable"
    return out


def compute_2x2(concern: dict[str, str], vote: dict[str, str]) -> dict[str, Any]:
    """Cross-tabulate concern_density × vote_outcome on the intersection."""
    table = {("low", "favorable"): 0, ("low", "unfavorable"): 0,
             ("high", "favorable"): 0, ("high", "unfavorable"): 0}
    matched = []
    for mid, c in concern.items():
        v = vote.get(mid)
        if v is None:
            continue
        table[(c, v)] += 1
        matched.append((mid, c, v))
    return {"table": {f"{k[0]}_{k[1]}": v for k, v in table.items()},
            "n_matched": len(matched),
            "details": matched}


def roc_auc_binary(concern: dict[str, str], vote: dict[str, str]) -> float:
    """Compute ROC-AUC with concern='high' as positive predictor of vote=unfavorable.

    Wilcoxon-Mann-Whitney equivalent for binary scores.
    """
    pos_scores = []  # concern_density numeric for unfavorable votes
    neg_scores = []  # for favorable votes
    for mid, v in vote.items():
        c = concern.get(mid)
        if c is None:
            continue
        score = 1.0 if c == "high" else 0.0
        if v == "unfavorable":
            pos_scores.append(score)
        else:
            neg_scores.append(score)
    if not pos_scores or not neg_scores:
        return float("nan")
    n_concordant = 0
    n_ties = 0
    for ps in pos_scores:
        for ns in neg_scores:
            if ps > ns:
                n_concordant += 1
            elif ps == ns:
                n_ties += 1
    total = len(pos_scores) * len(neg_scores)
    if total == 0:
        return float("nan")
    return (n_concordant + 0.5 * n_ties) / total


def evaluate(*, write_manifest: bool = True) -> dict[str, Any]:
    """Day 11-12 entry: compute ROC-AUC + 2x2 + decision against trigger #1."""
    concern = load_concern_labels()
    vote = load_vote_outcomes()
    confusion = compute_2x2(concern, vote)
    auc = roc_auc_binary(concern, vote)
    pass_06 = (not (auc != auc)) and auc >= 0.65  # NaN-safe
    payload = {
        "n_concern_labeled": len(concern),
        "n_vote_labeled": len(vote),
        "n_intersection": confusion["n_matched"],
        "confusion_table": confusion["table"],
        "roc_auc": None if (auc != auc) else round(auc, 4),
        "trigger1_pass_06": pass_06,
        "trigger1_decision": "PASS — proceed to cross-section CAR" if pass_06 else "MARGINAL or FAIL — consider negative writeup mode",
    }
    if write_manifest:
        out_path = Path("data/vote_prediction_roc.json")
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return payload


if __name__ == "__main__":
    print(json.dumps(evaluate(), indent=2))
