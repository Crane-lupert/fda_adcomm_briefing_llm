# Self-audit — Phase 1 Day 8 (2026-04-27 cont.)

## Day 8 deliverables

| # | Task | Status |
|---|---|---|
| 1 | Phase 1 full-sample 2-axis dispatch (178 briefings × 3 vendors) | **IN PROGRESS** (~12/178 at last check, ~70 min ETA) |
| 2 | vote_outcome.py module — HISTORICAL_OUTCOMES table (23 entries) + label_corpus | **DONE**; current corpus matches: 9 meetings (8 yes + 1 split) |
| 3 | vote_prediction.py module — concern × vote → ROC-AUC + 2x2 confusion + small-n CI | **DONE** (skeleton tested, ready for dispatch completion) |
| 4 | cross_section_car.py module — XBI-hedged CAR + spread + t-stat | **DONE** (yfinance integration, awaiting dispatch + ticker expansion) |

## 현재 문제점 inventory

| # | Issue | Severity | Plan |
|---|---|---|---|
| 1 | Full-sample dispatch is long-running (~70 min) — 178 × 3 = 534 calls × 5s/call. Background started, partial 12/178 cache | **medium** | Idempotent caching — resumable across sessions. Will complete in subsequent turns; vote_prediction reads cache directly. |
| 2 | HISTORICAL_OUTCOMES table only 23 entries; need ~50-80 to cover most of 178-briefing corpus + give ROC-AUC adequate sample | **medium** | Day 10 expansion: curate from STAT/BioPharma/FiercePharma archives. Each entry requires meeting_date + vote_count + outcome — manual research load ~5-8 min/entry. |
| 3 | Sponsor->ticker mapping in dryrun_pipeline.SPONSOR_TICKER_MAP covers ~30 names; full corpus needs broader coverage | medium | Day 10-11: extend via Yahoo Finance manual lookup for top 50 unique sponsor names emerging from llm_drug_extractor pass on full 178 briefings (Day 10). |

## 48h-kill-gate

- (a) **해결책 없는 문제?** No.
- (b) **해결책이 적용 시 목적 상실?** No — dispatch + table expansion are bounded work.
- (c) **48h 검증 가능?** Yes — dispatch completes within hours; table expansion bounded by curation time; both feasible across 1-2 more sessions.

**Decision**: continue. Allow dispatch to complete in background; resume Day 9-10 once cached.

## Phase 1 trigger early-warning

| # | Trigger | Threshold | Day 8 value |
|---|---|---|---|
| 1 | Vote ROC-AUC | <0.65 | 1 intersection so far (insufficient n); awaiting full dispatch + table expansion |
| 2 | Spread t-stat | <2.0 OR Sharpe<0.3 | n/a yet |
| 3 | Cross-LLM replication | <2/3 vendor agreement | n/a yet |
| 4 | Hard cap | Day 21 EOD | 13 days remaining |
| 5 | Spend | >$25 total | Phase 0 $0.75 + Day 8 dispatch est ~$8 = ~$8.75 / $25 (35%) |
| 6 | Realistic timing |Δ| | >50% | n/a yet (Day 16) |
| 7 | Final analyzable | <300 | likely fires (178 ceiling) — writeup-only mode acknowledged |
| 8 | Mailbox biotech overlap | signal | none received yet |

## Day 9-10 plan (next session)

1. Verify dispatch completion (cache file count = 178 × 3 = 534).
2. `vote_prediction.evaluate()` with full corpus + 2-axis κ check.
3. Expand `vote_outcome.HISTORICAL_OUTCOMES` table to ~50-80 entries (manual curation from public records).
4. Re-run `vote_outcome.run_label()` → expanded matched count.
5. Re-run `vote_prediction.evaluate()` with expanded vote labels → ROC-AUC eval (Phase 1 trigger #1, kill-gate).
