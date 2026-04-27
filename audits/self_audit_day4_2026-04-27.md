# Self-audit — Day 4 (2026-04-27 cont., Day 1+2+3+4 in same session)

## 1. Day 4 deliverables (planned vs done)

| # | Task | Plan target | Actual | Status |
|---|---|---|---|---|
| 1 | wayback fallback in `find_briefing_pdfs` | lift discovery yield 21% → 50%+ | 3-step chain implemented (live → fallback page → wayback availability API). Marginal gain — Wayback meeting-page coverage sparse | **partial — 178 stays** |
| 2 | full-sweep extract_text on remaining 148 | parsed yield ≥ 90% | **178/178 (100%) parsed**; 145/178 (81%) text ≥ 5KB | met (parse OK; <5KB cohort = scanned PDFs) |
| 3 | drug → sponsor mapping skeleton | openFDA endpoint + n=10 sample | 9 mappings on n=10; 4 valid (NARCAN/Evzio/Chymodiactin/Anesthesia → real biotech sponsor) + 5 noise (generic words like "Extended", "Release") | partial — Day 5 LLM extractor replaces naive regex |
| 4 | n=20 oracle pilot setup | sample + schema + cost est | 20-record sample at `data/oracle_sample_n20.json`, schema `v1`, cost est **$5.80** for 3-vendor (Opus dominates $4.80) | done with cost issue (see §2 below) |
| 5 | timing audit dry-run | trigger #6 spec evaluation | n=10 audit: **9/10 ≥2 sources agreeing**; median sources_agreeing=2; 1 insufficient | met (trigger #6 spec PASS at 90%) |

## 2. 현재 문제점 inventory

| # | Issue | Severity | Plan |
|---|---|---|---|
| 1 | Discovery yield 178/365 = 49% meeting-level (21% by individual meeting); fetched=178 < 200 trigger #1 floor by 22 | **high** | Day 5: build legacy URL fetcher (`/AdvisoryCommittees/CommitteesMeetingMaterials/Drugs/<AC>/<UCM-id>.htm` 2010-2015 patterns via Wayback) — estimated +30-80 meetings, sufficient to clear floor. Phase 0 plan §4 trigger #1 action: "1회 retry (period 축소 OR FDA archive alternative endpoint 시도)". This is the 1-time retry. |
| 2 | Oracle pilot cost $5.80 + n=10 dryrun $1-2 ≈ $7 risks Phase 0 cap. Opus 4.7 alone is $4.80 (83% of total). | **high** | Day 5: swap Opus 4.7 → google/gemma-2-27b-it (per CLAUDE.md fallback ensemble). Maintains 3-vendor diversity (Anthropic/Meta/Google). Re-estimated cost ~$1.30 for n=20 oracle, $1-2 dryrun = $2.30-3.30 well under $7 cap. |
| 3 | 33/178 (19%) parsed PDFs <5KB — likely scanned image PDFs requiring OCR | medium | Day 5: detect via PyPDF2 page count vs char ratio; flag for LLM-OCR (cost ~$0.50 for 33 single-page OCR). If text remains <5KB after OCR, exclude from oracle sample (don't penalize κ measurement with un-OCRable docs). |
| 4 | drug → sponsor extractor false positives (capitalized common words) | medium | Day 5: replace `extract_drug_candidates_from_text` with LLM extractor (Sonnet 4.6 single call per briefing, ~$0.005 each → $1 for full 178). |
| 5 | Trigger #1 marginal fail (178<200) but trigger #6 passes 90% on n=10 → core mechanism (timing window) is solid; only sample size is at risk | medium | Same as #1 |

## 3. 48h-kill-gate

- (a) **해결책 없는 문제?** No — every issue has a Day 5 path.
- (b) **해결책이 적용 시 목적 상실?** No — Opus→Gemma swap retains 3-vendor diversity (CLAUDE.md endorses fallback); legacy URL fetcher covers more years; LLM drug extractor improves precision without changing thesis.
- (c) **48h 검증 가능?** Yes — Day 5 deliverables address #1 (legacy fetch), #2 (model swap), #3 (OCR), #4 (LLM extractor).

**Decision**: continue → Day 5.

## 4. Phase 0 trigger status (Day 4 EOD)

| # | Trigger | Threshold | Day 4 value | Status |
|---|---|---|---|---|
| 1 | Briefing PDF availability | <200 fetched OR <70% release rate | **178 fetched** (just below 200 floor); 178/178 = 100% download success | **near-fire — Day 5 legacy fetch retry queued** |
| 2 | n=10 dry-run pass | <7/10 | discovery 9/10 (Day 2), timing 9/10 (Day 4), full-pipeline (4-axis LLM → vote → CAR) Day 5-6 | on track |
| 3 | 3-vendor Fleiss κ | <0.6 | n/a (Day 6) — sample selected; cost concern noted | on track with model swap |
| 4 | Phase 0 spend | >$7 | $0.00 (no LLM calls yet) | OK; Day 5 swap keeps within cap |
| 5 | arxiv/SSRN scoop | weekly | none Day 1 | next Day 7 (in 3 days) |
| 6 | Briefing→LLM timing window | measure fail | **9/10 (90%) sources agreeing ≥ 2** | **PASSED** (Phase 0 trigger #6 met early) |

Two relief signals:
- Trigger #6 (timing audit) explicitly PASSED at 90% — F1's distinctive contract met.
- Trigger #4 (spend) at $0.00 with $7 headroom before Day 5 LLM dispatch.

One risk:
- Trigger #1 marginal — Day 5 legacy URL fetch is the 1-time retry mechanism.

## 5. Day 5 plan

1. **Legacy 2010-2015 fetch** (Wayback for `/AdvisoryCommittees/CommitteesMeetingMaterials/Drugs/<AC-CamelCase>/...` URLs). Target: +30-80 meetings → cumulative ≥208 (clears trigger #1 floor 200).
2. **Oracle pilot model swap**: `oracle_pilot.py` → ENSEMBLE_MODELS_FALLBACK (Opus → Gemma-2-27b). Re-estimate cost.
3. **OCR fallback** for <5KB text PDFs (Phase 0 budget ~$0.50).
4. **drug→sponsor LLM extractor** (Sonnet 4.6 prompt: "extract proprietary drug names + manufacturers from this briefing"). Replace regex.
5. **n=20 oracle 3-vendor dispatch** + Fleiss κ computation (Day 6 work).
6. **Day 7 EOD kill-gate**: 7-AND eval — fetched ≥200, release ≥70%, n=10 dryrun ≥7/10, κ ≥0.6, spend ≤$7, scoop none, timing OK. **5 of 7 already met or on-track**; Day 5 Day 6 close the remaining 2 (#1 fetch via legacy + #3 κ via dispatch).
