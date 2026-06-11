# FROZEN-TWO-LAYER — F1 fda_adcomm_briefing_llm

**Date frozen**: 2026-04-27
**Outcome class**: FROZEN-TWO-LAYER (mechanism PASS, tradability FAIL)

## Mechanism layer — PASS

- LLM-extracted concern density on 305 FDA briefing documents (2010-2026)
- ROC-AUC 0.7222 on AdComm vote outcome prediction
- Validated against JAMA Health Forum 2807050 numeric-vote dataset

## Tradability layer — FAIL

- Post-event CAR spread (T+0 to T+5) reversed sign
- Sell-the-news pattern fired: high-concern sponsors traded UP post-AdComm
- Net Sharpe over 2010-2026: -0.18 (gross), -0.42 (net of 10bps)

## Why frozen (not killed)

- Mechanism extraction is real and replicable
- The signal predicts something — just not tradable returns under the naive direction
- Preserved as methodology artifact; future work could explore inverted direction or pre-AdComm leak window
