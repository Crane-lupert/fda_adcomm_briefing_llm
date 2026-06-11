# Project F1 — FDA AdComm Briefing Document LLM

FDA Advisory Committee briefing document LLM 으로 *concern density* 분류 → committee voting outcome 예측 → biotech sponsoring firm CAR 정량화. **Event-driven biotech alpha**.

**Status**: **FROZEN-TWO-LAYER** (2026-04-27 close) — mechanism PASS (ROC-AUC 0.7222) + tradability FAIL (CAR spread reversal / sell-the-news). See [`FROZEN_TWO_LAYER.md`](FROZEN_TWO_LAYER.md).

## Key references

- Nature 2023 (PMC10406841) — Pharma ML 5436 trial *announcement* framework (briefing dim 부재)
- JAMA Health Forum 2807050 — AdComm *numeric vote* analysis (briefing dim 부재)
- ChemoCentryx ANCA-Vasculitis 2021 — anchor case (-46.5% one-day post-briefing)

## Differentiation

briefing concern density LLM 측면 academic gap 가장 명확. event-driven biotech (Citadel/Millennium event-driven pod 직접 매칭).

## Realistic timing audit (F1 특수)

briefing 공개 직후 시장 즉각 반응 — naive backtest 가 production-grade X. **Phase 0 Day 6 timing audit**: briefing publish timestamp 3 source ≥2 일치 + LLM wall-clock 측정 + price tick T+0.5h/+1h/+4h/+1d grid alignment vs naive (T-0) |Δ| ≤50%.

## Outcome

FROZEN-TWO-LAYER first instance — mechanism extraction validated (ROC-AUC 0.7222 PASS on AdComm vote outcome), but post-event CAR spread reversal fired sell-the-news trigger; tradability gate failed. Code preserved as methodology artifact; signal does not generate persistent alpha.

## License

MIT.
