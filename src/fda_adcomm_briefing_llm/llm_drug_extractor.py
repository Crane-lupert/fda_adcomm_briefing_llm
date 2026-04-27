"""LLM-based drug name extractor (Day 5 design, Day 6 dispatch).

Replaces the naive regex extractor in `drug_sponsor.extract_drug_candidates_from_text`,
which produced false positives like 'Extended', 'Release', 'Spray' (capitalized
common words near 'briefing'). LLM understands FDA briefing structure and
emits structured JSON with proprietary brand names + their NDA/BLA holder.

Strategy:
  - Single Sonnet 4.6 call per briefing PDF text (first 30K chars)
  - Output schema: {"drug": "<brand>", "manufacturer": "<sponsor>", "is_investigational": true|false}
  - ~$0.005 per briefing × 178 briefings = ~$0.90 (well within Phase 0 budget)
  - Day 6 wires this into drug_sponsor.run_sample
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from . import manifest as M
from .openrouter_wrapper import get_client

PROMPT_TEMPLATE = (
    "You are an FDA briefing-document drug name extractor.\n"
    "Task: identify proprietary drug names (brand) AND their sponsor "
    "(NDA/BLA holder) discussed in the following FDA Advisory Committee "
    "briefing text. Ignore generic chemistry words and trial endpoint names.\n\n"
    "Output strict JSON (no commentary):\n"
    '{"drugs": [{"brand": "<name>", "manufacturer": "<sponsor>", '
    '"is_investigational": true|false, "evidence": "<one-sentence quote>"}]}\n\n'
    "If multiple drugs are mentioned, list each. If none clearly identified, "
    'return {"drugs": []}.\n\n'
    "BRIEFING TEXT:\n<<<\n{text}\n>>>\n\n"
    "JSON:"
)


def extract_drugs(client, parsed_text: str, *, max_chars: int = 30_000, model: str = "anthropic/claude-sonnet-4-6") -> list[dict[str, Any]]:
    """Single-call LLM extraction. Returns list of drug dicts."""
    prompt = PROMPT_TEMPLATE.replace("{text}", parsed_text[:max_chars])
    resp = client.complete(model=model, prompt=prompt, max_tokens=600, temperature=0.0)
    try:
        content = resp["choices"][0]["message"]["content"]
    except (KeyError, IndexError):
        return []
    # Strip ```json ... ``` markers if present.
    content = content.strip()
    if content.startswith("```"):
        content = content.split("```", 2)[1]
        if content.startswith("json"):
            content = content[4:]
    try:
        parsed = json.loads(content)
    except (json.JSONDecodeError, ValueError):
        return []
    return parsed.get("drugs", [])


def run_extract_for_meeting(client, briefing_record: dict) -> list[dict[str, Any]]:
    """Extract drugs for one parsed briefing record."""
    parsed = briefing_record.get("parsed_path")
    if not parsed or not Path(parsed).exists():
        return []
    text = Path(parsed).read_text(encoding="utf-8", errors="ignore")
    drugs = extract_drugs(client, text)
    return drugs


def run_sample(limit: int = 20) -> int:
    """Day 6 entry: run LLM drug extraction on `limit` parsed briefings.

    Logs results to manifest_drug_sponsor.jsonl with source='llm_extracted'.
    Returns total drugs extracted.
    """
    bf = M.read_jsonl("briefing_fetch")
    parsed = [r for r in bf if r.get("status") in ("parsed", "parsed_cached") and r.get("text_chars", 0) >= 5000]
    if not parsed:
        return 0
    client = get_client()
    total = 0
    for r in parsed[:limit]:
        drugs = run_extract_for_meeting(client, r)
        for d in drugs:
            M.append_jsonl("drug_sponsor", {
                "meeting_id": r["meeting_id"],
                "drug_name": d.get("brand", ""),
                "sponsor_name": d.get("manufacturer", ""),
                "is_investigational": d.get("is_investigational", False),
                "evidence": d.get("evidence", ""),
                "source": "llm_extracted",
                "status": "extracted",
            })
            total += 1
    return total


if __name__ == "__main__":
    print(json.dumps({"module": "llm_drug_extractor", "status": "skeleton ready", "model": "anthropic/claude-sonnet-4-6"}, indent=2))
