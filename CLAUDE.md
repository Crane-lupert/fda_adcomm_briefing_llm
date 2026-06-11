# Project F1 — FDA AdComm Briefing Document LLM

> FDA Advisory Committee briefing document (FDA staff 가 약 우려 자세히 적은 자유 텍스트, AdComm 회의 며칠 전 공개) LLM 으로 *concern density* 분류 → committee voting outcome 예측 → biotech sponsoring firm CAR 정량화. Y-replacement portfolio 의 **event-driven biotech** weapon, launched 2026-04-27. **daemon-free** (Gate F ✓).
>
> Reference validation: `<internal>/meta-harness/audits/2026-04-27-fda-adcomm-briefing-reference-validation.md`. Phase 0 plan: `<internal>/meta-harness/audits/2026-04-27-project-fda-adcomm-phase0-plan.md`. Overnight prompt: `<internal>/meta-harness/audits/2026-04-27-project-fda-adcomm-overnight-start-prompt.md`.

---

## Purpose

FDA AdComm briefing PDF 의 *concern density* (FDA staff 의 우려 표현 빈도 + tone + tracking severity) LLM 분류 → AdComm 회의 vote outcome (favor / oppose / split) 예측 → biotech sponsoring firm 의 forward CAR (briefing→vote 48-72h + post-vote 1m). 사람이 일일이 읽기엔 분량 큼 (briefing 자체 평균 200-400p) → LLM 24h 자동화 가치.

**핵심 가설**: briefing 의 concern density high quintile = vote 부결 확률 ↑ = biotech 주가 폭락 (예: ChemoCentryx ANCA-Vasculitis treatment briefing 후 -46.5%). LLM 으로 *briefing 전체 텍스트* 의 concern severity score 추출 + AdComm vote outcome 예측 → cross-section CAR.

**기여**: Nature 2023 (PMC10406841, 5436 trial *announcement*) + JAMA Health Forum 2807050 (*numeric vote* 만) 의 부족 측면 = **briefing concern density LLM** 부재. event-driven biotech alpha (Citadel/Millennium event-driven pod 직접 매칭).

---

## Dependencies (공유 인프라)

- FDA AdComm calendar archive (FDA.gov 무료, 2010-2026 ~30 회의/y, 총 ~480 event)
- briefing document PDF (FDA.gov advisory committee 페이지 무료, PDF download)
- AdComm vote 결과 (FDA Federal Register + transcript)
- biotech sponsoring firm price (yfinance 무료, 1m intraday + daily)
- OpenRouter: `shared_utils.openrouter_client.OpenRouterClient(project="fda_adcomm")`, project cap=$15
- Atomic IO: `shared_utils.atomic_io.atomic_write_json + FileLock` (commit `f4719d1`)
- **SEC daemon 사용 X** (Gate F ✓). filer_ontology 도 미사용 (FDA sponsor → ticker mapping 별도)
- 체크포인트: 매일 08:00 / 20:00 KST `portfolio-coordination/checkpoints/<date>/fda-adcomm.md`
- Mailbox: `<internal>/portfolio-coordination/mailbox/fda_adcomm_briefing_llm/`

---

## Phase Scope

### Phase 0 — Week 1 (Day 1-7): calendar fetch + briefing PDF + dry-run + κ + timing audit
- Day 1: repo init + manifest skeleton + FDA AdComm calendar fetch + arxiv/SSRN 6m timing window 사전 조사 + daemon-free Gate F 재확인
- Day 2-3: briefing PDF download (~480 event 의 most), PDF parsing (pdfminer + LLM fallback)
- Day 4: 3-vendor LLM ensemble n=20 oracle pilot (Opus + Sonnet + Llama)
- Day 5: Fleiss κ ≥0.6 verify (4-class concern severity → 2-class fallback 가능)
- Day 6: **briefing→LLM-arrival timing audit** (briefing publish timestamp 3 source 일치 + LLM wall-clock 평균/std/max 측정 + price tick T+0.5h/+1h/+4h/+1d grid alignment)
- **Day 7 EOD 단일 kill gate (7 AND)**: briefing release rate ≥70% + fetched ≥200/480 + dry-run ≥7/10 + κ ≥0.6 + spend ≤$7 + scoop 미발견 + timing window 측정 OK

### Phase 1 — Week 2-3 (Day 8-21): full sample + realistic execution + dashboard
- Day 8-12: full sample LLM inference (~480 event)
- Day 13-15: cross-section CAR + realistic execution backtest (price tick at T+Xh, naive T-0 vs realistic Δ |≤50%|)
- Day 16-18: rigor pass (FDR, DSR, bootstrap, contamination audit, firm-name masking)
- Day 19-20: Streamlit dashboard + writeup 8-12p
- Day 21: hard cap

---

## Day-by-Day Gate (요약)

- Day 1 EOD: calendar fetch + manifest + Gate F 재확인
- Day 5 EOD: briefing PDF ≥200 + dry-run ≥5/10 + κ initial measure
- **Day 7 EOD: 단일 kill gate 7 AND**
- Day 14 EOD: realistic execution backtest mid-check (naive vs realistic Δ measure)
- Day 21 EOD: hard cap

Y kill 의 18시간 single-burst 패턴 회피 — daily checkpoint + self-audit + abandon mechanical + briefing→LLM timing audit 의 4중 안전망.

---

## Abandon Criteria (4-category, Phase 별 ≥3)

상세: reference-validation §4.

### Phase 0
1. **[Data-validity]** Day 5 EOD briefing PDF fetch < 200/480 → fetch retry 1회만, 미달 시 중단
2. **[Mechanism]** Day 6 n=20 pilot Fleiss κ < 0.6 → 4-class → 2-class 단순화 1회만, 재미달 시 중단
3. **[Data-validity]** Day 6 timing audit fail (briefing publish timestamp 3 source ≥2 일치 X 또는 LLM wall-clock unstable) → spec 수정 1회만, 재미달 시 중단
4. **[Resource]** Phase 0 spend > $7 → Phase 1 진입 보류
5. **[Product-market]** **arxiv/SSRN "FDA briefing LLM cross-section CAR" 신규 paper 출현 (6m timing window scoop)** → 즉시 중단

### Phase 1
1. **[Mechanism]** Day 14 realistic vs naive |Δ alpha| > 50% → execution risk 수용 불가, freeze
2. **[Mechanism]** Day 17 cross-section spread Sharpe < 0.4 OR FDR-adjusted alpha |t| < 2.0 → negative writeup
3. **[Resource]** Day 21 EOD hard cap
4. **[Data-validity]** Final analyzable sample (briefing + vote + CAR all aligned) < 150 → power 부족, writeup-only
5. **[Product-market]** mailbox X/β2 mailbox 통한 biotech overlap signal → orthogonality test

---

## Realistic Timing Audit (F1 특수)

**핵심 risk**: briefing 공개 직후 시장 즉각 반응 — naive backtest (T-0 price 사용) 가 production-grade 가 아님. LLM 분석 wall-clock + briefing publish timestamp + price tick 의 정합성 audit 의무.

### Audit spec

1. **Briefing publish timestamp** = FDA.gov advisory committee 페이지 + PDF metadata + Federal Register 3 source 의 ≥2 일치 시점 사용
2. **LLM wall-clock** = dry-run n=10 의 3-vendor ensemble 평균/std/max 측정 (Phase 0 Day 6, manifest_timing_audit.json)
3. **Price tick grid** = briefing publish + 0.5h / +1h / +4h / +1d 4 grid 에서 alpha 측정
4. **Naive vs Realistic** = T-0 alpha vs T+wall-clock alpha 의 |Δ| 측정. ≤50% 통과 시에만 published claim (Phase 0 trigger #3 + Phase 1 trigger #1)

상세: phase0-plan §Realistic Timing Audit.

---

## Inter-Repo Mailbox

QR Scout 멤버 간 파일 메시지 버스. 가입 사유: shared-utils + buy-side weapon 목적 동일 + cross-repo coordination (X/β2 와 biotech overlap test).

- Inbox: `<internal>/portfolio-coordination/mailbox/fda_adcomm_briefing_llm/`
- 절차: `<internal>/portfolio-coordination/mailbox/SCHEMA.md`
- 자동 감지: SessionStart + UserPromptSubmit hook
- 가입 5단계: `<internal>/meta-harness/templates/qr-scout-mailbox-onboarding.md`

처리: 응답 도입부 "📬 처리: N건" (0건 생략). 발신: `mailbox/<target>/<ISO>-fda_adcomm_briefing_llm-<slug>.md`. **금지**: secret / .env / API key.

---

## 통계 Rigor Checklist

- [ ] IS/OOS: 2010-2018 IS, 2019-2026 OOS (frozen)
- [ ] FDR (concern severity × horizon × Big4 sponsor stratify = ~12 검정)
- [ ] Deflated Sharpe Ratio
- [ ] Bootstrap CI B=1000, cluster by event
- [ ] Newey-West 표준오차
- [ ] FF5+momentum 직교화
- [ ] Realistic timing audit (T-0 vs T+wall-clock)
- [ ] Contamination audit (LLM cutoff Jan 2026 vs briefing date 분포 + firm-name masking + drug-name masking)

---

## Skill Harness

- `.claude/skills/abandon-criteria/SKILL.md` v1.1 — 매 phase 시작 invoke
- `.claude/skills/drift-watchdog/SKILL.md` — 매 phase 감사 invoke
- `.claude/skills/karpathy-guidelines/SKILL.md` — 4원칙
- `.claude/skills/repo-autonomy-overnight/SKILL.md` — overnight 자율

---

## Deliverables

**공통**:
- [ ] GitHub public repo + README
- [ ] Streamlit dashboard URL
- [ ] Paper draft 8-12p (SSRN, Nature 2023 / JAMA 2807050 extension positioning)
- [ ] Interview demo 5분 + CV/LinkedIn 1-line

**close 경로별** (`<internal>/meta-harness/reports/`):
- Success → `{{YYYY-MM-DD}}-fda-adcomm-paper-practical.md`
- Mechanical kill → `{{YYYY-MM-DD}}-fda-adcomm-postmortem.md`
- Timing audit fail → ABANDONED.md + scope reduction proposal

---

## 핵심 차별화

- vs β2 (8-K Item 4.02): event-driven 동일 단 source (FDA briefing vs SEC 8-K) + sector (biotech vs all) 직교
- vs Z (CAM Drift, closed): event-driven 강함 (cross-section drift 아닌 hard event)
- vs C2 (USPTO): biotech vs R&D-intensive (overlap 가능 — pharma 가 patent 도 많음, mailbox 통한 orthogonality test)
- vs disclosure_decay (meta-tool): F1 = direct alpha, advisor 는 disclosure_decay
