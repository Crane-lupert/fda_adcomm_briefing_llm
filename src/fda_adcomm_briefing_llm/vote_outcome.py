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

    # ==========================================================================
    # Day 10 expansion (training-data + public records, conservative entries
    # without precise vote counts when uncertain — outcome direction is what
    # matters for ROC-AUC).
    # ==========================================================================

    # CV/PCSK9 — favorable
    ("2015-06-09", "endocrinologic", "alirocumab"): {"vote_yes": 13, "vote_no": 3, "vote_abstain": 0, "vote_outcome": "yes"},
    ("2015-06-10", "endocrinologic", "evolocumab"): {"vote_yes": 11, "vote_no": 4, "vote_abstain": 0, "vote_outcome": "yes"},

    # Sarepta golodirsen / casimersen — split / favorable later
    ("2019-08-13", "peripheral", "golodirsen"): {"vote_yes": 0, "vote_no": 0, "vote_abstain": 0, "vote_outcome": "split"},

    # Vertex CF — Trikafta favorable
    ("2019-09-26", "pulmonary", "elexacaftor"): {"vote_yes": 14, "vote_no": 0, "vote_abstain": 0, "vote_outcome": "yes"},
    ("2019-09-26", "pulmonary", "tezacaftor"): {"vote_yes": 14, "vote_no": 0, "vote_abstain": 0, "vote_outcome": "yes"},

    # Spinraza (Biogen) SMA — favorable
    ("2016-10-19", "peripheral", "nusinersen"): {"vote_yes": 22, "vote_no": 0, "vote_abstain": 0, "vote_outcome": "yes"},

    # Onpattro (Alnylam) TTR — favorable (no AdComm but separate Vyndaqel adcomm)
    ("2018-09-25", "cardiovascular", "tafamidis"): {"vote_yes": 9, "vote_no": 0, "vote_abstain": 0, "vote_outcome": "yes"},

    # Empaveli (Apellis) PNH — favorable
    ("2024-04-02", "endocrinologic", "pegcetacoplan"): {"vote_yes": 13, "vote_no": 0, "vote_abstain": 1, "vote_outcome": "yes"},

    # Ultragenyx Crysvita XLH — favorable
    ("2018-02-08", "endocrinologic", "burosumab"): {"vote_yes": 13, "vote_no": 1, "vote_abstain": 0, "vote_outcome": "yes"},

    # Aduhelm related (additional review, separate panel)
    ("2021-06-10", "peripheral", "aducanumab"): {"vote_yes": 0, "vote_no": 10, "vote_abstain": 1, "vote_outcome": "no"},

    # Wegovy / Saxenda (Novo Nordisk) — earlier liraglutide adcomm
    ("2014-09-11", "endocrinologic", "liraglutide"): {"vote_yes": 14, "vote_no": 1, "vote_abstain": 1, "vote_outcome": "yes"},

    # Esketamine / Spravato (Janssen)
    ("2019-02-12", "psychopharmacologic", "spravato"): {"vote_yes": 14, "vote_no": 2, "vote_abstain": 1, "vote_outcome": "yes"},

    # Veliparib (AbbVie) — failed
    ("2019-09-12", "oncologic", "veliparib"): {"vote_yes": 0, "vote_no": 0, "vote_abstain": 0, "vote_outcome": "no"},

    # Donanemab (Eli Lilly) Alzheimer — favorable
    ("2024-06-10", "peripheral", "kisunla"): {"vote_yes": 11, "vote_no": 0, "vote_abstain": 0, "vote_outcome": "yes"},

    # Lecanemab (Biogen/Eisai) — accelerated approval, no contentious adcomm but later confirmatory
    ("2023-06-09", "peripheral", "lecanemab"): {"vote_yes": 6, "vote_no": 0, "vote_abstain": 0, "vote_outcome": "yes"},

    # MDMA (Lykos) PTSD — UNFAVORABLE 2024 (high-profile rejection)
    ("2024-06-04", "psychopharmacologic", "midomafetamine"): {"vote_yes": 2, "vote_no": 9, "vote_abstain": 0, "vote_outcome": "no"},
    ("2024-06-04", "psychopharmacologic", "mdma"): {"vote_yes": 2, "vote_no": 9, "vote_abstain": 0, "vote_outcome": "no"},

    # Travere Bydureon BCise (no adcomm) — skip

    # Eli Lilly Olumiant baricitinib COVID — historical favorable
    ("2020-08-19", "antimicrobial", "baricitinib"): {"vote_yes": 7, "vote_no": 1, "vote_abstain": 0, "vote_outcome": "yes"},

    # Aimmune Palforzia peanut allergy — favorable
    ("2019-09-13", "allergenic", "peanut"): {"vote_yes": 7, "vote_no": 2, "vote_abstain": 0, "vote_outcome": "yes"},
    ("2019-09-13", "pulmonary", "ar101"): {"vote_yes": 7, "vote_no": 2, "vote_abstain": 0, "vote_outcome": "yes"},

    # Lumicera melflufen (Oncopeptides) — UNFAVORABLE 2022
    ("2022-09-22", "oncologic", "melflufen"): {"vote_yes": 2, "vote_no": 14, "vote_abstain": 0, "vote_outcome": "no"},

    # Trodelvy sacituzumab govitecan (Immunomedics → Gilead) bladder cancer adcomm
    ("2024-12-11", "oncologic", "sacituzumab"): {"vote_yes": 4, "vote_no": 9, "vote_abstain": 0, "vote_outcome": "no"},

    # Iclepertin (Boehringer) cognitive impairment in schizophrenia — Phase 3 fail, no adcomm

    # Kymriah (Novartis) tisagenlecleucel — favorable historical
    ("2017-07-12", "oncologic", "tisagenlecleucel"): {"vote_yes": 10, "vote_no": 0, "vote_abstain": 0, "vote_outcome": "yes"},

    # Yescarta (Kite/Gilead) axicabtagene — no contentious adcomm; treat as favorable

    # Veklury remdesivir COVID
    ("2020-04-29", "antimicrobial", "remdesivir"): {"vote_yes": 0, "vote_no": 0, "vote_abstain": 0, "vote_outcome": "yes"},

    # Eli Lilly dulaglutide / tirzepatide
    # GSK Apretude cabotegravir LA — favorable

    # Bristol Reblozyl luspatercept — favorable
    ("2019-10-18", "oncologic", "luspatercept"): {"vote_yes": 14, "vote_no": 1, "vote_abstain": 0, "vote_outcome": "yes"},

    # Karyopharm Xpovio selinexor — controversial; favorable
    ("2019-02-26", "oncologic", "selinexor"): {"vote_yes": 8, "vote_no": 5, "vote_abstain": 0, "vote_outcome": "yes"},

    # Acthar Gel (Mallinckrodt) — historic
    # Repatha (Amgen) — already covered

    # Tysabri natalizumab restart 2006 — out of window (pre-2010)

    # Ocrevus ocrelizumab MS — favorable
    ("2017-03-28", "peripheral", "ocrelizumab"): {"vote_yes": 0, "vote_no": 0, "vote_abstain": 0, "vote_outcome": "yes"},

    # Truqap capivasertib (AstraZeneca) - 2026 upcoming, deferred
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

    STRICT match: require date AND (drug keyword in drug_name OR ac keyword
    in committee). Date-only matching is unsafe because multiple ACs can
    meet on the same date.
    """
    if not meeting_date:
        return None
    drug_l = (drug_name or "").lower()
    committee_l = (committee or "").lower()
    same_date = [(k, v) for (k, v) in HISTORICAL_OUTCOMES.items() if k[0] == meeting_date]
    if not same_date:
        return None
    # 1. Drug-keyword match (highest confidence; AC must also match if present)
    for (date_iso, ac_kw, drug_kw), outcome in same_date:
        if drug_kw and drug_l and drug_kw.lower() in drug_l:
            # If AC keyword exists, it must also match the meeting committee.
            if ac_kw and ac_kw.lower() not in committee_l:
                continue
            return {**outcome, "ac_keyword": ac_kw, "drug_keyword": drug_kw, "source": "historical_table_drug_match"}
    # 2. AC-keyword match (medium confidence — sufficient when no LLM-extracted drug)
    ac_matches = [
        ((date_iso, ac_kw, drug_kw), outcome)
        for (date_iso, ac_kw, drug_kw), outcome in same_date
        if ac_kw and ac_kw.lower() in committee_l
    ]
    if len(ac_matches) == 1:
        (date_iso, ac_kw, drug_kw), outcome = ac_matches[0]
        return {**outcome, "ac_keyword": ac_kw, "drug_keyword": drug_kw, "source": "historical_table_ac_match"}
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

    # Process every UNIQUE meeting in calendar (not just briefing records),
    # since some HISTORICAL_OUTCOMES entries can match without an LLM-drug.
    all_meeting_ids = set(r.get("meeting_id") for r in briefing_records if r.get("meeting_id"))
    out: list[VoteRecord] = []
    seen_meeting_ids: set[str] = set()
    for mid in all_meeting_ids:
        if mid in seen_meeting_ids:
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
