# Self-audit — Day 1 (2026-04-27)

> Trigger: Day 1 EOD (FDA endpoint daemon-free 검증 + 인프라 구축 + scoop check). Phase 0 plan §6 self-audit 양식.

## 1. 현재 문제점 inventory (치명도 순)

| # | Issue | Severity | Status |
|---|---|---|---|
| 1 | shared_utils import via `sys.path.insert` (runtime mutation) | low | mitigated runtime, queue editable-install for Day 2 |
| 2 | Windows cp949 default codec broke `resume.py` Unicode print | low | fixed (TextIOWrapper UTF-8 wrap) |
| 3 | `openrouter-config.yaml` lacks `fda_adcomm_briefing_llm` entry → default cap=4 (per_project) | low | mailbox request sent to portfolio_coordination |
| 4 | `pyproject.toml` declares pdfminer/yfinance/httpx but no venv yet | low | Day 2 — `uv sync` |
| 5 | live FDA HTTP fetch not yet exercised (Day 1 stayed offline-tests-only) | low | Day 2 dry-run scope |
| 6 | OPENROUTER_API_KEY env not yet set (no LLM call attempted Day 1) | none | first call is Day 4 dry-run; user-managed env |

No high or critical severity issues.

## 2. 각 문제별 자체 해결책

1. shared_utils path → Day 2 add `[tool.uv.sources]` or `pip install -e ../portfolio-coordination/shared-utils` to make `import shared_utils` work without `sys.path` mutation.
2. cp949 → already applied (TextIOWrapper).
3. openrouter-config → mailbox request sent (mailbox/portfolio_coordination/20260427T2050-...). Until applied, default cap=4 sufficient (3-vendor ensemble per call needs ≤3 concurrent).
4. venv → Day 2 first task before live HTTP / LLM work.
5. live HTTP → Day 2 deliverable per phase0-plan §1.
6. OPENROUTER_API_KEY → user sets in shell env; resume.py + self-audit will verify presence on Day 4.

## 3. 48h-kill-gate

- (a) **해결책 없는 문제 있나?** No — all 6 issues have concrete remediation.
- (b) **해결책 있어도 적용 시 레포 목적 상실?** No — none threaten vote prediction / CAR / 3-vendor ensemble / daemon-free / timing audit.
- (c) **48h 내 검증 재시도 가능?** Yes — Day 2 deliverables cover #1, #4, #5; #3 awaits coord ack but does not block Phase 0 dry-run.

**Decision**: continue. Proceed to Day 2.

## 4. 검증 task results 요약

- `briefing_parse.sanity_check_anchors()` — 4-axis anchor regex compiles + matches synthetic sample (concern_density=1, safety=3, efficacy=2, data_quality=3, precedent=1).
- `fda_calendar._parse_meeting_date / _slug` — robust to MM/DD/YYYY and "Month DD, YYYY" formats; rejects garbage.
- `manifest.init_global() / append_jsonl / read_jsonl / manifest_summary` — atomic write via shared_utils.atomic_io OK; daemon_free + gate_F_verified flags persisted.
- `openrouter_wrapper.estimate_phase0_calls()` — 180 calls Phase 0 estimate, comfortably below project soft cap when integrated.
- `resume.main()` — recommends "Day 1-2: run fda_calendar.fetch_all() to populate manifest_calendar.jsonl" ✓
- Scoop check (3 queries) — no F1-angle paper found; SSRN 3825062 (options microstructure) confirmed orthogonal (audits/scoop_check_2026-04-27.md).

## 5. Phase 0 trigger status (Day 1 snapshot)

| # | Trigger | Threshold | Day 1 value | Status |
|---|---|---|---|---|
| 1 | Briefing PDF availability | <200 OR <70% release | n/a (Day 5 eval) | on track |
| 2 | n=10 dry-run pass | <7/10 | n/a (Day 5-6 eval) | on track |
| 3 | 3-vendor Fleiss κ | <0.6 | n/a (Day 6 eval) | on track |
| 4 | Phase 0 spend | >$7 | $0.00 | OK |
| 5 | arxiv/SSRN scoop | weekly | none found | OK |
| 6 | Briefing→LLM timing window | measure fail | n/a (Day 5-6) | on track |

No trigger fired. No 48h-kill-gate condition met.

## 6. Decisions (commit log entries)

- Gate F deny rule strengthened: `mcp__sec_*`, `mcp__edgar_*`, `mcp__sec-edgar_*`, curl/wget SEC URL patterns, `Bash(python*sec_client*)` added to `.claude/settings.json` deny.
- 10 manifests + resume entry point + atomic_io reuse via shared_utils.
- 4-axis anchor schema codified in `briefing_parse.SECTION_ANCHORS_4AXIS` (concern_density / safety / efficacy / data_quality / precedent) — note schema lists 5 keys but reference-validation §1.3 4-axis = (concern_density / safety-vs-efficacy / data_quality / precedent); `safety` and `efficacy` will be combined into one safety-vs-efficacy axis at LLM-prompt time, while anchor extraction keeps them separate for higher recall.
- 3-vendor ensemble: Opus 4.7 + Sonnet 4.6 + Llama-3.3-70b (fallback Gemma-2-27b for vendor diversity Gate E).
- Spend cap self-enforced in `manifest_global.json` (Phase 0 $7, total $25).

## 7. Next session entry (Day 2 morning)

1. Read RESUMABLE.md if present (none expected).
2. `python -m fda_adcomm_briefing_llm.resume` → confirms NEXT ACTION = calendar fetch.
3. uv venv setup OR `pip install -e ../portfolio-coordination/shared-utils && pip install -e .[dev]`.
4. `python -c "from fda_adcomm_briefing_llm import fda_calendar; ms=fda_calendar.fetch_dry_run(20); print(len(ms))"` — live FDA fetch dry-run.
5. Begin briefing PDF download module.
6. Continue weekly arxiv/SSRN scoop check at Day 7.
