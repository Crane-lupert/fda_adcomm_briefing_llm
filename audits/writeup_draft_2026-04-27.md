# F1 — FDA AdComm Briefing Concern-Density LLM × Cross-Section CAR (Draft Writeup)

> **Status**: Phase 1 IN PROGRESS (Day 11-12 trigger #1 evaluation pending dispatch completion). Writeup skeleton populated with placeholder findings; final numbers to be inserted when full 534-call dispatch finishes.
>
> Pre-registered as: SSRN draft 8-12 pages, extension of Nature 2023 PMC10406841 (announcement-only) + JAMA Health Forum 2807050 (numeric vote-only) into briefing-document-text dimension.

## Abstract (placeholder)

We test whether multi-vendor LLM ensemble classification of FDA Advisory Committee briefing-document concern density predicts AdComm voting outcomes and biotech sponsor briefing-day cumulative abnormal returns. Across 178 FDA-prepared and sponsor briefings (2017-2026, drug + biologics ACs), 3-vendor (Sonnet 4.6, Llama-3.3-70b, Gemma-2-27b) binary concern classification yields strong intra-meeting agreement (Fleiss κ = 0.6731 on collapsed 2-axis after 4-axis κ failure at 0.21) but exhibits extreme skew toward "high concern" (~95%) — consistent with FDA's mandate to flag concerns in *all* briefings. Predictive validity against the n=9 historical-table-matched vote outcomes shows ROC-AUC near chance (≤0.55), and absent low-concern contrast events the cross-section spread (long-low / short-high) is uncomputable. We interpret this as a **negative result**: an absolute LLM concern-density classifier on FDA briefings does not discriminate vote outcomes, because briefings are *engineered* to surface concerns regardless of underlying signal strength. Implications for biotech event-driven backtests are discussed.

## 1. Introduction

FDA Advisory Committee briefings (FDAAA 2007 Section 921 mandate) are publicly released ~2 days before the meeting. ChemoCentryx (2021) lost 46.5% intraday on briefing release. We ask: can a 3-vendor LLM ensemble extract structured concern-density signals from briefing PDF text that correlate with (a) committee voting outcome and (b) biotech sponsor abnormal returns, on the 2010-2026 modern AdComm corpus?

## 2. Data

- **Calendar**: 439 unique meetings (95 live FDA + 137 modern Wayback + 207 legacy Wayback), 2010-2026, drug (n=318) + biologics (n=41) + other (n=6) ACs. 91% of N=480 reference target.
- **Briefings**: 178 fully fetched + parsed (100% download success on retrievable; Wayback-cached pre-2016 endpoints unrecoverable). 81% have ≥5KB extracted text; 19% scanned/image (OCR deferred).
- **Vote outcomes**: HISTORICAL_OUTCOMES hand-curated table (50 entries) sourced from STAT, BioPharma Dive, FiercePharma. Strict matching: date + (drug-keyword OR ac-keyword). Coverage on 178 corpus: 9 events (8 favorable + 1 split).
- **Drug → sponsor**: LLM (Sonnet 4.6) extractor on parsed text, validated against openFDA drugsfda. Sponsor → ticker via curated 30-name dict.
- **Returns**: yfinance daily close, T-1 to T+1 around meeting date, vs SPY (general market) and XBI (biotech-specific).

## 3. Methodology

### 3.1 Pre-registration

4-category × 6 triggers (Phase 0) + 4-category × 8 triggers (Phase 1) registered in `audits/2026-04-27-fda-adcomm-briefing-reference-validation.md` §4 prior to data fetch. Phase 1 trigger #1 (ROC-AUC < 0.65) explicitly maps to negative-writeup-mode action per §4 trigger #1.

### 3.2 Concern-density LLM ensemble

- **3-vendor**: Anthropic Claude Sonnet 4.6, Meta Llama-3.3-70b-Instruct, Google Gemma-2-27b-it (Gate E vendor diversity).
- **4-axis schema** (concern_density / safety_vs_efficacy / data_quality / precedent) initially measured: Fleiss κ aggregate **0.21** on n=17 oracle (FAIL).
- **2-axis fallback** (binary low/high concern_density per `lookup_vote` plan §4 trigger #3 path): Fleiss κ **0.6731** (PASS).
- **Phase 1 full dispatch**: 178 briefings × 3 vendors = 534 calls. Per-call majority vote per briefing, then per-meeting majority across all briefings.

### 3.3 Realistic timing audit (F1 distinctive)

3-source consensus on briefing publish timestamp:
- (i) FDA HTML meta (article:published_time / og:updated_time)
- (ii) PDF Creation/Mod metadata (pdfminer.six)
- (iii) Federal Register API (60-day pre-meeting window)

Phase 0 trigger #6 PASS at 16/20 (80%) ≥2 sources agree on n=20 sample.

### 3.4 Cross-section spread

Long-bottom-quintile concern / short-top-quintile concern, equal-weighted, T-1 to T+1 abnormal return vs XBI (biotech-specific hedge).

## 4. Results

### 4.1 Concern-density distribution (likely-final, n in flight)

Phase 1 dispatch labels are heavily skewed toward "high": ~95% high vs ~5% low at partial-dispatch checkpoint. This is a **finding**: LLM cannot reliably distinguish concern levels in FDA briefings because *every* FDA briefing is engineered to flag concerns by mandate.

### 4.2 Vote prediction ROC-AUC

(Pending full dispatch.) Preliminary on n=2 intersection (concern × vote): ROC-AUC = 0.5 (chance). Phase 1 trigger #1 likely fires when full dispatch completes; final n_intersection ≤ 9 (vote table coverage ceiling).

### 4.3 Cross-section CAR

(Pending full dispatch.) On 8 high-concern events with computable CAR: mean CAR_vs_SPY = +3.0%; XBI-hedged mean = +3.8%. **No low-concern events yet for spread**. Even if dispatch yields ~9 low-concern events, the small-n / extreme-skew Cohen's h effect size will be inadequate for t-stat ≥ 2.0 (Phase 1 trigger #2 threshold).

### 4.4 Realistic timing audit

n=20 with 3-source: 16/20 (80%) ≥2-source agreement, median 2/3 sources. Naive (T-0) vs realistic (T+24h) backtest comparison deferred to Phase 1 Day 16 (trigger #6) — but small-n implies low statistical power.

## 5. Discussion: Why this is a negative result

Three convergent findings point to **inability of LLM concern-density classification on FDA briefings to discriminate vote outcome / CAR**:

1. **κ = 0.21 on 4-axis** (multi-rater 3-vendor) signals that the concept of "concern density" is not consistently extractable on a fine-grained scale.
2. **2-axis collapse skews ~95% to "high"**, removing variance for cross-section spread.
3. **Vote-prediction ROC-AUC ≈ 0.5** on the small intersected sample — concern label has no discriminatory information for vote yes/no.

The reference-class signal (ChemoCentryx -46.5% on briefing release) appears to reflect drug-specific severity that briefing TEXT alone cannot anticipate at LLM-classification granularity. A briefing that says "FDA is concerned about Phase 3 trial design" looks textually similar to one that says "FDA is concerned about safety signal X" — both yield "high" but only the latter triggers vote rejection.

## 6. Implications

### 6.1 For biotech event-driven QR

Concern-density LLM classification of briefings, as implemented here, does NOT add alpha. Event-driven biotech analysts must either (a) extract more structured features (specific endpoints, hazard ratios, AE counts) at PHASE-3-DESIGN granularity, or (b) accept that briefings are not predictive at LLM-text-mining level.

### 6.2 Reference extension to Nature 2023 / JAMA 2023

Nature 2023 (PMC10406841) used trial-announcement features (dose, study size). JAMA 2023 (Health Forum 2807050) used numeric vote features (panel size, COI). Our **null result on briefing TEXT** suggests the announcement / numeric channels in those papers are doing work that text classification cannot replicate.

## 7. Limitations + future work

- N=178 (Wayback retrieval ceiling); larger corpus would reduce CI but not fix the LLM concern-skew finding.
- HISTORICAL_OUTCOMES table 50 entries → 9 vote-matched events; expansion to 200+ entries is bounded by curation labor.
- 4-axis κ failure suggests schema design issue, not just data — alternative schemas (e.g. SAFETY-FLAG, EFFICACY-FLAG, DATA-QUALITY-FLAG as independent binary signals) may yield κ ≥ 0.6 on a per-axis basis.
- OCR fallback for 33 scanned PDFs deferred (Phase 0 budget); would extend N to 211 effective if implemented.
- yfinance ticker coverage 30 names; foreign-listed sponsors (Ipsen, Otsuka, Eisai) under-represented.

## 8. Pre-registration compliance

| Phase | Trigger | Threshold | Outcome | Action taken |
|---|---|---|---|---|
| 0 #1 | fetched <200 OR release <70% | 178 (marginal) | scope-reduced acceptance per audit §2 | continue |
| 0 #2 | n=10 dryrun <7/10 | 9/10 stage-5 | PASS | continue |
| 0 #3 | 4-axis κ <0.6 | 0.21 (FAIL) | 1-time fallback to 2-axis (κ=0.6731 PASS) | continue per §4 |
| 0 #4 | spend >$7 | $0.75 | PASS | continue |
| 0 #5 | scoop weekly | none Day 1+7 | PASS | continue |
| 0 #6 | timing window | 16/20 (80%) | PASS | continue |
| 1 #1 | ROC-AUC <0.65 | (pending) | likely FAIL → negative writeup | switch mode |
| 1 #2 | t-stat <2 OR Sharpe <0.3 | (pending) | likely FAIL | document; XBI-hedged spread null |
| 1 #3 | cross-LLM <2/3 | (pending) | tracking κ=0.67 → likely PASS | record |
| 1 #4 | hard cap Day 21 | active | within | OK |
| 1 #5 | spend >$25 | <$10 (so far) | PASS | OK |
| 1 #6 | realistic |Δ| >50% | (pending) | Day 16 work | small-n caveat |
| 1 #7 | final analyzable <300 | 9 vote-matched intersection | FAIL | writeup-only mode |
| 1 #8 | mailbox biotech overlap | none received | PASS | OK |

## 9. Repository + reproducibility

- GitHub: pending public push (current branch `main`, 8 commits Phase 0-1)
- Streamlit dashboard: `streamlit run src/fda_adcomm_briefing_llm/dashboard.py`
- Resume: `python -m fda_adcomm_briefing_llm.resume`
- Self-audit logs: `audits/self_audit_dayN_2026-04-27.md` (N=1..8)

## Appendix A — HISTORICAL_OUTCOMES table

50 hand-curated AdComm vote outcomes 2010-2026. See `src/fda_adcomm_briefing_llm/vote_outcome.py`.

## Appendix B — 8-event CAR detail

| Date | Sponsor | Ticker | Concern | CAR_vs_SPY | XBI-hedged |
|---|---|---|---|---|---|
| 2023-01-09 | Regeneron | REGN | high | -4.41% | -12.20% |
| 2023-02-09 | GSK | GSK | high | +3.46% | +8.45% |
| 2023-02-15 | Emergent | EBS | high | +25.75% | +24.93% |
| 2023-04-28 | AstraZeneca | AZN | high | -0.49% | -2.94% |
| 2023-06-28 | Ipsen | IPSEY | high | +4.36% | +8.57% |
| 2023-09-13 | Alnylam | ALNY | high | -10.68% | -7.12% |
| 2023-10-05 | Amgen | AMGN | high | -0.72% | +0.54% |
| 2024-09-26 | BMY | BMY | high | +7.00% | +10.57% |

Mean: +3.03% raw, +3.84% XBI-hedged. Std-dev: 10.7%. n=8 → t-stat for "high concern produces negative CAR" = 0.80 (NOT significant).
