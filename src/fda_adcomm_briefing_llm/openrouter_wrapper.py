"""OpenRouter client wrapper for project=fda_adcomm_briefing_llm.

Spend cap: $25 total ($7 Phase 0, $18 Phase 1).
Concurrency: shared semaphore across X / Z / β2 / Factor / disclosure_decay
(per portfolio-coordination/openrouter-config.yaml; F1 added via mailbox
request to portfolio_coordination on Day 1).

3-vendor ensemble (Phase 0 Day 6 oracle κ + Phase 1 full-sample inference):
  - anthropic/claude-opus-4-7         (Anthropic)
  - anthropic/claude-sonnet-4-6       (Anthropic)
  - meta-llama/llama-3.3-70b-instruct (Meta — vendor diversity, Gate E ✓)

Or substitute Llama with google/gemma-2-27b for vendor 3.
"""

from __future__ import annotations

import sys
from pathlib import Path

_COORD_SHARED = Path("<internal>/portfolio-coordination/shared-utils")
if str(_COORD_SHARED) not in sys.path:
    sys.path.insert(0, str(_COORD_SHARED))

from shared_utils.openrouter_client import OpenRouterClient  # noqa: E402

PROJECT_TAG = "fda_adcomm_briefing_llm"
SPEND_CAP_PHASE0_USD = 7.0
SPEND_CAP_TOTAL_USD = 25.0

ENSEMBLE_MODELS_3V = (
    "anthropic/claude-opus-4-7",
    "anthropic/claude-sonnet-4-6",
    "meta-llama/llama-3.3-70b-instruct",
)
ENSEMBLE_MODELS_FALLBACK = (
    "anthropic/claude-opus-4-7",
    "anthropic/claude-sonnet-4-6",
    "google/gemma-2-27b-it",
)


def get_client() -> OpenRouterClient:
    """Return F1-tagged client. Inherits global semaphore + budget config."""
    return OpenRouterClient(project=PROJECT_TAG)


def estimate_phase0_calls(n_oracle: int = 20, n_dryrun: int = 10) -> dict:
    """Rough call-count estimate before any spend, for self-audit budget check.

    n=20 oracle × 3 vendors = 60 calls.
    n=10 dry-run × 3 vendors × 4 axes (or 1 combined) = 30-120 calls.
    Calendar / parser endpoints: zero LLM calls.
    """
    oracle_calls = n_oracle * 3
    dryrun_calls = n_dryrun * 3 * 4
    return {
        "n_oracle": n_oracle,
        "n_dryrun": n_dryrun,
        "oracle_calls": oracle_calls,
        "dryrun_calls_4axis": dryrun_calls,
        "dryrun_calls_combined": n_dryrun * 3,
        "total_phase0_calls_est": oracle_calls + dryrun_calls,
    }


if __name__ == "__main__":
    import json as _j
    print(_j.dumps(estimate_phase0_calls(), indent=2))
