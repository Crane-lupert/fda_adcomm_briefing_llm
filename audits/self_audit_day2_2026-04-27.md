# Self-audit — Day 2 (2026-04-27 cont., same calendar day per spec acceleration)

> Trigger: Day 2 deliverables (live FDA calendar fetch + briefing PDF discovery skeleton). Phase 0 plan §6 self-audit 양식.

## 1. Day 2 deliverables (planned vs done)

| # | Task | Plan target | Actual | Status |
|---|---|---|---|---|
| 1 | live FDA AdComm calendar fetch | ≥ 100 meetings | 100 records / 95 unique URLs (2020-2026) | met (raw count); 95 unique just below — Wayback (2010-2022 backfill) Day 3 closes gap |
| 2 | briefing PDF discovery + download skeleton | discovery OK on n=3 sanity | 10-meeting dry-run: 9/10 yield, 25 briefings (15 fda_prepared + 10 joint) | done |
| 3 | URL pattern documentation | — | meeting URL = `/advisory-committees/advisory-committee-calendar/<...meeting-...>` ; briefing PDF = `/media/<id>/download` ; year-materials index linked from per-AC page | done (in fda_calendar.py docstring) |

## 2. 현재 문제점 inventory

| # | Issue | Severity | Plan |
|---|---|---|---|
| 1 | Live calendar 2020-2026 stops at 95 unique; reference target N=480 requires 2010-2019 Wayback backfill | medium | Day 3: build wayback_fetch.py |
| 2 | Role classifier returns 0 'sponsor' on 10-meeting sample — FDA anchor text is generic, sponsor-vs-FDA distinction comes from inside the PDF metadata or first-page header | medium | Day 3: improve via PDF metadata + first-page text inspection in briefing_parse.extract_text |
| 3 | manifest_calendar.jsonl has 100 records but only 95 unique URLs (5 dupes from overlap of multi-year AC fetch sweeps) | low | Day 3: add dedup pass before downstream consumption |
| 4 | No PDF download executed yet (only discovery / link enumeration) | low | Day 3: download_pdf wired into discover_briefings_for_meetings |
| 5 | pdfminer.six not yet installed (extract_text deferred to Day 3) | low | `pip install pdfminer.six` Day 3 morning |

## 3. 48h-kill-gate

- (a) 해결책 없는 문제? **No** — every issue has a concrete Day 3 path.
- (b) 해결책이 적용 시 목적 상실? **No** — neither Wayback dependency nor classifier improvement threatens core thesis.
- (c) 48h 검증 가능? **Yes** — Day 3 deliverables address all 5.

**Decision**: continue → Day 3 (Wayback historical backfill + briefing PDF download + parse).

## 4. Phase 0 trigger status (Day 2 EOD snapshot)

| # | Trigger | Threshold | Day 2 value | Status |
|---|---|---|---|---|
| 1 | Briefing PDF availability | <200 fetched OR <70% release | 25 fetched on 10 meetings; release rate 90% | early signal OK |
| 2 | n=10 dry-run pipeline pass | <7/10 | 9/10 briefing-discovery pass; full pipeline (parse → LLM → vote → CAR) Day 4-6 | early OK |
| 3 | 3-vendor Fleiss κ | <0.6 | n/a (Day 6) | on track |
| 4 | Phase 0 spend | >$7 | $0.00 (no LLM calls yet) | OK |
| 5 | arxiv/SSRN scoop | weekly | none on Day 1 check | OK (next Day 7) |
| 6 | Briefing→LLM timing window | measure fail | n/a (Day 5-6) | on track |

No trigger fired.

## 5. Day 3 plan (preview)

1. Install pdfminer.six (`pip install pdfminer.six` or `uv pip install`).
2. wayback_fetch.py: hit `web.archive.org/web/<year-snapshot>/...` for 2010-2022 per-AC pages, parse meeting links via same `_parse_meeting_date` helper.
3. download_pdf wired across full calendar (95 unique × ~2.5 briefings = ~240 PDFs; budget ~50MB at avg 200KB/PDF).
4. extract_text via pdfminer.six → cache in `data/cache/parsed/<meeting>__<role>.txt`. Sanity: assert text length ≥ 5KB on 90% of FDA-prepared briefings.
5. role classifier improvement: PDF metadata + first-page text inspection.
6. dedup pass on calendar manifest.
7. Day 3 EOD: report parsed_text yield + role distribution post-improvement.
