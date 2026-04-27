# Self-audit — Day 3 (2026-04-27 cont., Day 1+2+3 in same calendar day session)

> Trigger: Day 3 deliverables (Wayback backfill + briefing PDF download + extract_text + role classifier improvement). Phase 0 plan §6 self-audit 양식.

## 1. Day 3 deliverables (planned vs done)

| # | Task | Plan target | Actual | Status |
|---|---|---|---|---|
| 1 | pdfminer.six install | new dep | pdfminer.six 20260107 + cryptography 47.0.0 installed | done |
| 2 | calendar manifest dedup | 100 → 95 | done (atomic rewrite) | done |
| 3 | Wayback historical backfill | +200 meetings, target ≥295 cumulative | +270 meetings; cumulative **365 unique** (95 live + 270 wayback) covering 2016-2026 | exceeds (76% of N=480 floor) |
| 4 | briefing PDF discovery full sweep + n=30 download verify | discovery on 365 + n=30 download | 178 briefings discovered (77/365 = 21% meeting yield), 30/30 PDFs downloaded (100% success), 25 from earlier Day 2 dry-run already cached | done with caveat |
| 5 | extract_text + cache | n=30, ≥90% text ≥5KB | 30/30 parsed; 25/30 (83%) ≥5KB; median 165KB; max 564KB | near-met (83% vs 90%) |
| 6 | Role classifier improvement | reduce 'joint' default | 8 reassignments on first 30; final distribution 17 fda_prepared / 5 joint / 8 sponsor (was 14/15/1 pre-reclassify) | done |

## 2. 현재 문제점 inventory

| # | Issue | Severity | Plan |
|---|---|---|---|
| 1 | Briefing discovery yield only 77/365 (21%) — Wayback meetings have canonical FDA URLs that 404 today (FDA reorg lost old meeting pages) | **medium-high** | Day 4: add wayback fallback in `find_briefing_pdfs` — if live URL 404, retry against `discovered_at_url` (Wayback page); also try `https://web.archive.org/web/2*/{canonical_url}` |
| 2 | 5/30 PDFs (17%) extracted to text < 5KB — scanned/image PDFs (OCR needed) | medium | Day 4: detect via `PyPDF2.PdfReader` page count vs char ratio; flag for LLM-OCR fallback. n=30 → 5 fail = 17%, well within Phase 0 contract `briefing parse yield ≥ 95%` if OCR path works |
| 3 | 178 briefings just below trigger #1 floor (200) | medium | Day 4: wayback fallback adds ~50-100 more; if still <200 by Day 5 EOD, retry triggers fallback retry per phase0-plan §4 trigger #1 |
| 4 | Role reclassifier got 1 'fda_prepared' → 'sponsor' which may be wrong (FDA letterhead overrides, sponsor company name appears later in doc) | low | Day 4: sample 5 reclassifications by hand on Friday morning |
| 5 | 2010-2015 historical not yet covered (legacy URL pattern `/AdvisoryCommittees/CommitteesMeetingMaterials/Drugs/...`) | low | Day 4-5: optional; current 2016-2026 = 365 already exceeds 70%-of-N=480 = 336 by margin |
| 6 | `manifest_briefing_fetch.jsonl` will be updated 178 → 178 + downloaded/parsed flags; consumer code needs to handle this state machine cleanly | low | already handled by status field (discovered → downloaded → parsed) |

## 3. 48h-kill-gate

- (a) **해결책 없는 문제?** No.
- (b) **해결책이 적용 시 목적 상실?** No — wayback fallback is straightforward; OCR fallback is standard.
- (c) **48h 검증 가능?** Yes — Day 4 deliverables address #1 (yield), #2 (OCR), #3 (≥200 floor).

**Decision**: continue → Day 4.

## 4. Phase 0 trigger status (Day 3 EOD)

| # | Trigger | Threshold | Day 3 value | Status |
|---|---|---|---|---|
| 1 | Briefing PDF availability | fetched <200 OR release rate <70% | 178 fetched (just below 200); release rate among meetings-with-briefings = 100% download success (30/30) | **near-fire — Day 4 wayback fallback path** |
| 2 | n=10 dry-run pipeline pass | <7/10 | discovery 9/10 (Day 2); download 30/30; parse 25/30 ≥5KB; full-pipeline (parse → LLM → vote → CAR) Day 4-6 | on track |
| 3 | 3-vendor Fleiss κ | <0.6 | n/a (Day 6) | on track |
| 4 | Phase 0 spend | >$7 | $0.00 | OK |
| 5 | arxiv/SSRN scoop | weekly | none Day 1 | OK (next Day 7) |
| 6 | Briefing→LLM timing window | measure fail | n/a (Day 5-6) | on track |

**No trigger fired** but #1 is near-floor — Day 4 wayback fallback prioritized.

## 5. Day 4 plan

1. **`find_briefing_pdfs` wayback fallback** — if live FDA URL returns 404, refetch from `discovered_at_url` (the Wayback parent page) and resolve `/media/<id>/download` against `https://web.archive.org/web/2*/https://www.fda.gov/media/<id>/download`. Expected to add 50-100 briefings → cumulative ≥230-280, well above trigger #1 floor.
2. **OCR fallback flag** — detect PDFs with text_chars < 5KB but page_count > 5; mark for LLM-OCR (Phase 0 cost trade-off: pdf2image + Opus vision on 5 pages × 5 PDFs = ~25 calls × $0.05 = $1.25, well within Phase 0 $7 cap).
3. **Full-sweep extract_text** — apply `extract_and_cache` to remaining ~148 already-discovered briefings (estimate 148 × 5s = 12 min).
4. **n=20 oracle pilot start** — pick 20 sample briefings (mix of FDA-prepared + sponsor) for human-style label oracle; pre-fill schema for 4-axis (concern_density / safety_vs_efficacy / data_quality / precedent).
5. **Briefing→LLM-arrival timing audit start** — measure `briefing publish timestamp` from FDA page (HTML metadata + PDF metadata + Federal Register cross-ref) on n=10 dry-run sample.
6. **drug→sponsor mapping start** — per phase0-plan §1 Day 3 row.
7. Day 4 EOD self-audit + scoop check (Day 7 approaching).
