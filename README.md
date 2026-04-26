# Project F1 — FDA AdComm Briefing Document LLM

FDA Advisory Committee briefing document (FDA staff 가 약 우려 적은 자유 텍스트, AdComm 회의 며칠 전 공개) LLM 으로 *concern density* 분류 → committee voting outcome 예측 → biotech sponsoring firm CAR 정량화. **Event-driven biotech alpha**, **daemon-free** (Gate F ✓).

**Status**: Phase 0 (planned, 2026-04-27 launched).

## Key references

- Nature 2023 (PMC10406841) — Pharma ML 5436 trial *announcement* framework (briefing dim 부재)
- JAMA Health Forum 2807050 — AdComm *numeric vote* analysis (briefing dim 부재)
- ChemoCentryx ANCA-Vasculitis 2021 — anchor case (-46.5% one-day post-briefing)

## Differentiation

briefing concern density LLM 측면 academic gap 가장 명확. event-driven biotech (Citadel/Millennium event-driven pod 직접 매칭).

## Realistic timing audit (F1 특수)

briefing 공개 직후 시장 즉각 반응 — naive backtest 가 production-grade X. **Phase 0 Day 6 timing audit 의무**: briefing publish timestamp 3 source ≥2 일치 + LLM wall-clock 측정 + price tick T+0.5h/+1h/+4h/+1d grid alignment vs naive (T-0) |Δ| ≤50% 통과 시에만 published claim.

## Portfolio context

QR Scout buy-side weapon, event-driven biotech pod. Targets Citadel / Millennium event-driven / Point72 / Bridgewater event.

## Related (meta-harness)

- Reference validation: `d:/vscode/meta-harness/audits/2026-04-27-fda-adcomm-briefing-reference-validation.md`
- Phase 0 plan: `d:/vscode/meta-harness/audits/2026-04-27-project-fda-adcomm-phase0-plan.md`
- Overnight start prompt: `d:/vscode/meta-harness/audits/2026-04-27-project-fda-adcomm-overnight-start-prompt.md`
- Portfolio rules: `d:/vscode/meta-harness/docs/portfolio-research-rules.md`
