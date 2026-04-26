# Scoop check — Day 1 (2026-04-27)

> Phase 0 trigger #5 weekly monitor. arxiv / SSRN / Google Scholar 동일 angle (FDA AdComm briefing × LLM × concern density × vote prediction × biotech CAR) 신규 paper 출현 확인.

## Queries run

1. `FDA Advisory Committee AdComm briefing document LLM concern density vote prediction biotech CAR 2025 2026`
2. `advisory committee briefing concern density NLP large language model biotech sponsor abnormal return`
3. `arxiv SSRN FDA AdComm advisory committee briefing document text mining stock returns 2026`

## Findings

### Confirmed prior anchors (already in reference-validation)
- Nature 2023 PMC10406841 — ML 5436 trial *announcement* (briefing dim X)
- JAMA Health Forum 2807050 — AdComm *numeric vote* (briefing dim X)

### Newly surfaced — orthogonality assessment

#### SSRN 3825062 — Wu, Borochin, Golec — "Informed Options Trading Before FDA Drug Advisory Committee Meetings"
- **Methodology snippet** (per search excerpt + abstract via SSRN search panel — direct fetch returned 403): focuses on options-market microstructure (IV, volume) BEFORE AdComm meetings, examining information leakage to traders who receive nonpublic reports.
- **Briefing PDF text used?** No (microstructure paper).
- **LLM applied?** No.
- **Vote prediction?** No (focus on pre-meeting price formation).
- **Biotech CAR cross-section?** Tangential (event-window returns possibly, but not the cross-sectional concern-density spread that F1 targets).
- **Orthogonality verdict**: **ORTHOGONAL to F1**. SSRN 3825062 = options pre-meeting microstructure; F1 = briefing PDF text × LLM × 4-axis × vote ROC-AUC + cross-section CAR. Different data input, different ML method, different outcome. F1 narrow novel angle intact.

#### STAT News 2026-03-09 — "FDA advisory committee meetings fade as controversial decisions grow"
- News article, not academic. Reports FDA held only 14 AdComm meetings in 2025 (down from 38 in 2024) and went against panel advice on 3/7 (43%) cases vs 16% (2020-2024).
- **Implication for F1 sample**: 2025 sample of N≈14 meetings is materially below earlier years. Reference-validation gross sample (480 meetings, 2010-2026) still holds because 2010-2024 dominates the 16-yr window. Phase 0 dry-run will measure post-2024 release-rate sensitivity.
- **Scoop verdict**: not a scoop — no LLM × briefing analysis published.

#### Center4Research / BioSpace 2025 retrospective + AABB CAR-T regulatory framework
- News + regulatory — no ML / NLP angle. Not a scoop.

### Verdict (Day 1)

**No scoop on F1 angle**. NARROW NOVEL holds. Continue weekly monitor (Day 7, Day 14, Day 21).

## Next monitor

- Day 7 EOD (Phase 0 kill-gate): re-run with refined queries + scan arxiv listing under q-fin.GN for last-2-week submissions.
- Day 14 mid-checkpoint: same.
- Day 21 EOD: final pre-publish scan.
