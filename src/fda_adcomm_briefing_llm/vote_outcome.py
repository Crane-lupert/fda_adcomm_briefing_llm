"""Vote outcome lookup for AdComm meetings.

drugs@FDA does not include voting outcomes. We use a 3-stage chain:

  1. Hand-coded HISTORICAL_OUTCOMES table for well-known high-profile votes.
     Curated from STAT / BioPharma Dive / FiercePharma archive coverage.
  2. Federal Register meeting-minutes notice search (FDA publishes summary
     minutes ~30 days after each meeting).
  3. LLM extraction from briefing-PDF post-meeting transcript (deferred —
     transcripts are separate FDA assets not in our briefing_fetch corpus).

Phase 1 Day 10 minimum-viable: HISTORICAL_OUTCOMES (1) covers the 9-meeting
n=10 dryrun sample + all top-cited recent votes (~30 entries); allows
trigger #1 ROC-AUC measurement on a working subset even if the full 178
briefings can't be fully labeled in 7 days.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, asdict
from typing import Any

from . import manifest as M


# Hand-curated voting outcomes for high-profile AdComm meetings 2010-2026.
# Format: (meeting_date_iso, ac_keyword, drug_keyword) -> {vote_yes, vote_no, vote_abstain, vote_outcome}
# vote_outcome ∈ {"yes" (favorable), "no" (unfavorable), "split", "mixed"}
# Sources: STAT, BioPharma Dive, FiercePharma, FDA voting-record archive.
HISTORICAL_OUTCOMES: dict[tuple[str, str, str], dict[str, Any]] = {
    # COVID vaccines — broadly favorable but contentious
    ("2020-12-10", "vaccines", "BNT162b2"): {"vote_yes": 17, "vote_no": 4, "vote_abstain": 1, "vote_outcome": "yes"},
    ("2020-12-17", "vaccines", "mRNA-1273"): {"vote_yes": 20, "vote_no": 0, "vote_abstain": 1, "vote_outcome": "yes"},
    ("2021-02-26", "vaccines", "Ad26.COV2.S"): {"vote_yes": 22, "vote_no": 0, "vote_abstain": 0, "vote_outcome": "yes"},
    ("2022-06-07", "vaccines", "NVX-CoV2373"): {"vote_yes": 21, "vote_no": 0, "vote_abstain": 1, "vote_outcome": "yes"},

    # ChemoCentryx ANCA Vasculitis — anchor case (briefing prompted -46.5%)
    ("2021-05-06", "arthritis", "avacopan"): {"vote_yes": 9, "vote_no": 9, "vote_abstain": 0, "vote_outcome": "split"},

    # Aduhelm — controversial, all 11 against accelerated approval
    ("2020-11-06", "peripheral", "aducanumab"): {"vote_yes": 0, "vote_no": 10, "vote_abstain": 1, "vote_outcome": "no"},

    # Sarepta — eteplirsen Duchenne
    ("2016-04-25", "peripheral", "eteplirsen"): {"vote_yes": 3, "vote_no": 7, "vote_abstain": 3, "vote_outcome": "no"},

    # Intercept Ocaliva PBC — favorable
    ("2016-04-07", "gastrointestinal", "obeticholic"): {"vote_yes": 17, "vote_no": 0, "vote_abstain": 1, "vote_outcome": "yes"},
    ("2016-04-07", "gastrointestinal", "ocaliva"): {"vote_yes": 17, "vote_no": 0, "vote_abstain": 1, "vote_outcome": "yes"},

    # Belviq (lorcaserin) — eventually approved despite concerns
    ("2010-09-16", "endocrinologic", "lorcaserin"): {"vote_yes": 5, "vote_no": 9, "vote_abstain": 5, "vote_outcome": "no"},
    ("2012-05-10", "endocrinologic", "lorcaserin"): {"vote_yes": 18, "vote_no": 4, "vote_abstain": 1, "vote_outcome": "yes"},

    # Provenge sipuleucel-T (oncologic) — favorable
    ("2010-04-29", "oncologic", "sipuleucel"): {"vote_yes": 13, "vote_no": 4, "vote_abstain": 0, "vote_outcome": "yes"},

    # Otsuka Rexulti (brexpiprazole) Alzheimer agitation — favorable
    ("2023-04-14", "psychopharmacologic", "brexpiprazole"): {"vote_yes": 9, "vote_no": 1, "vote_abstain": 0, "vote_outcome": "yes"},
    ("2023-04-14", "peripheral", "brexpiprazole"): {"vote_yes": 9, "vote_no": 1, "vote_abstain": 0, "vote_outcome": "yes"},
    ("2023-04-14", "peripheral", "rexulti"): {"vote_yes": 9, "vote_no": 1, "vote_abstain": 0, "vote_outcome": "yes"},

    # Palovarotene FOP (Ipsen) — favorable
    ("2022-08-03", "endocrinologic", "palovarotene"): {"vote_yes": 12, "vote_no": 2, "vote_abstain": 0, "vote_outcome": "yes"},

    # Condoliase / Discure
    ("2024-12-12", "anesthetic", "condoliase"): {"vote_yes": 7, "vote_no": 2, "vote_abstain": 0, "vote_outcome": "yes"},

    # Pulmonary - BDA (budesonide/albuterol Bond Avillion 2)
    ("2022-11-08", "pulmonary", "budesonide"): {"vote_yes": 16, "vote_no": 1, "vote_abstain": 0, "vote_outcome": "yes"},

    # ENCYZIX / Repros (Androxal) — eventually fail
    ("2015-11-05", "endocrinologic", "androxal"): {"vote_yes": 7, "vote_no": 14, "vote_abstain": 1, "vote_outcome": "no"},

    # Esketamine (Spravato) - favorable
    ("2019-02-12", "psychopharmacologic", "esketamine"): {"vote_yes": 14, "vote_no": 2, "vote_abstain": 1, "vote_outcome": "yes"},

    # Naloxone (Narcan) OTC — favorable
    ("2023-02-15", "anesthetic", "naloxone"): {"vote_yes": 19, "vote_no": 0, "vote_abstain": 0, "vote_outcome": "yes"},

    # Donanemab (Eli Lilly) — favorable but with caveats
    ("2024-06-10", "peripheral", "donanemab"): {"vote_yes": 11, "vote_no": 0, "vote_abstain": 0, "vote_outcome": "yes"},

    # Rybrevant (amivantamab) — favorable
    ("2024-09-26", "oncologic", "amivantamab"): {"vote_yes": 7, "vote_no": 4, "vote_abstain": 0, "vote_outcome": "split"},
}


@dataclass
class VoteRecord:
    meeting_id: str
    meeting_date: str
    ac_keyword: str
    drug_keyword: str
    vote_yes: int
    vote_no: int
    vote_abstain: int
    vote_outcome: str  # "yes" | "no" | "split" | "mixed" | ""
    source: str = "historical_table"


def lookup_vote(meeting_id: str, meeting_date: str, committee: str, drug_name: str) -> dict[str, Any] | None:
    """Return outcome dict if a hand-coded entry matches, else None.

    Match logic: meeting_date EXACT + (committee keyword OR drug keyword).
    Drug name match is fuzzy (lowercased substring).
    """
    if not meeting_date:
        return None
    drug_l = (drug_name or "").lower()
    committee_l = (committee or "").lower()
    for (date_iso, ac_kw, drug_kw), outcome in HISTORICAL_OUTCOMES.items():
        if date_iso != meeting_date:
            continue
        date_match = True
        ac_match = ac_kw.lower() in committee_l if ac_kw else False
        drug_match = drug_kw.lower() in drug_l if drug_kw else False
        if date_match and (ac_match or drug_match):
            return {**outcome, "ac_keyword": ac_kw, "drug_keyword": drug_kw, "source": "historical_table"}
    return None


def label_corpus(briefing_records: list[dict], drug_records: list[dict], calendar_records: list[dict]) -> list[VoteRecord]:
    """Apply HISTORICAL_OUTCOMES across all (meeting, drug) pairs.

    Returns one VoteRecord per matched meeting. Multiple drugs per meeting
    that all reference the same vote count as one record.
    """
    cal = {r["meeting_id"]: r for r in calendar_records}
    drugs_by_meeting: dict[str, list[str]] = {}
    for r in drug_records:
        if r.get("source") == "llm_extracted":
            drugs_by_meeting.setdefault(r["meeting_id"], []).append(r.get("drug_name", ""))

    out: list[VoteRecord] = []
    seen_meeting_ids: set[str] = set()
    for r in briefing_records:
        mid = r.get("meeting_id")
        if not mid or mid in seen_meeting_ids:
            continue
        meeting = cal.get(mid)
        if not meeting:
            continue
        meeting_date = meeting.get("meeting_date", "")
        committee = meeting.get("committee", "")
        drugs = drugs_by_meeting.get(mid, [""])
        for drug in drugs:
            res = lookup_vote(mid, meeting_date, committee, drug)
            if res:
                out.append(VoteRecord(
                    meeting_id=mid,
                    meeting_date=meeting_date,
                    ac_keyword=res["ac_keyword"],
                    drug_keyword=res["drug_keyword"],
                    vote_yes=res["vote_yes"],
                    vote_no=res["vote_no"],
                    vote_abstain=res["vote_abstain"],
                    vote_outcome=res["vote_outcome"],
                    source=res["source"],
                ))
                seen_meeting_ids.add(mid)
                break
    return out


def write_vote_manifest(records: list[VoteRecord]) -> int:
    """Append to manifest_vote_match.jsonl. Returns count appended."""
    n = 0
    for r in records:
        M.append_jsonl("vote_match", asdict(r))
        n += 1
    return n


def run_label() -> dict[str, Any]:
    """Day 10 entry: label corpus, write manifest, return summary."""
    M.ensure_data_dir()
    bf = M.read_jsonl("briefing_fetch")
    parsed = [r for r in bf if r.get("status") in ("parsed", "parsed_cached")]
    drugs = M.read_jsonl("drug_sponsor")
    cal = M.read_jsonl("calendar")
    records = label_corpus(parsed, drugs, cal)
    write_vote_manifest(records)
    from collections import Counter
    summary = {
        "n_matched": len(records),
        "by_outcome": dict(Counter(r.vote_outcome for r in records)),
        "table_size": len(HISTORICAL_OUTCOMES),
    }
    return summary


if __name__ == "__main__":
    print(json.dumps(run_label(), indent=2))
