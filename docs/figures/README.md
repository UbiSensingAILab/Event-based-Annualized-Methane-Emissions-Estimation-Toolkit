# Figures of the revised manuscript and SI (EAMEET v1.0.3, state of 2026-12-07)

Generated figures, named by their number in the revised manuscript (MS) and Supporting Information (SI). Figures S1–S3
and S8 of the SI are drawn diagrams and are not reproduced here. Every file is a copy of the output of the script listed;
re-running the script regenerates it (see `EAMEET_v1/RUNBOOK.md` for the run order).

| File | Document | Source script |
|---|---|---|
| Figure_4_revised_plume_counts.png (panel a alone: Figure_4a_plume_counts_panel.png) | MS Fig. 4 | `case study/cs1_figure4.py` |
| Figure_5_revised_cs1_emissions.png | MS Fig. 5 (joint-ensemble total 1.68 Tg [1.52, 1.87]; structural variants 1.52–2.84 Tg; GFEI v3.0 oil and gas 0.95 Tg) | `case study/cs1_figures.py` + `cs1_figure5_composite.py` |
| Figure_6_cs2_distributions.png | MS Fig. 6 | `case study/Case_study_No2.ipynb` |
| Figure_7_cs2_breakdown.png / .pdf / .svg | MS Fig. 7 (annual total 511.7 t [250.3, 904.7]) | `case study/cs2_figure7.py` |
| Figure_S5_conditional_duration.png / .svg, Figure_S5a_conditional_duration.svg | earlier drafts of SI Fig. S4 (temporal bound of a PRE; hand-drawn) | hand-drawn SVG |
| FigureS5_duration_workflow.png / .pdf / .svg | SI Fig. S5 (600 dpi PNG and vector) | `EAMEET_v1/figure_s5_duration_workflow.py` |
| Figure_S6_type1_workflow.png / .svg | SI Fig. S6 | `make_figure_s6.py` (run from this folder) |
| Figure_S7_weibull_fit.png | SI Fig. S7 | `case study/cs2_figure_s7.py` |
| Figure_S9_cs1_event_example.png | SI Fig. S9 | `case study/cs1_figure_s9.py` |
| Figure_S10_type1_inputs.png | SI Fig. S10 | `case study/cs2_figure_s10.py` |
| Figure_S11_cs2_sankey.png | SI Fig. S11 | `case study/cs2_sankey.py` |
| Figure_S12_cs1_occupancy_posterior.png | SI Fig. S12 (posterior occupancy vs. persistence) | `case study/Case_study_No1.ipynb` |
| Figure_S13_rate_duration_pairs.png | SI Fig. S13 | `case study/cs2_joint_sampling.py` |
| Figure_S14_cs2_coverage_sweep.png | SI Fig. S14 | `case study/cs2_coverage_sweep.py` |
| Figure_S15_annual_truth_validation.png | SI Fig. S15 | `EAMEET_v1/validate_annual_truth.py` |
| Figure_S16_synthetic_coverage_sweep.png | SI Fig. S16 | `EAMEET_v1/validate_annual_truth.py --only coverage` |

Generated but not embedded in the SI (the corresponding results are reported in tables):

| File | Content | Source script |
|---|---|---|
| Figure_occupancy_recovery_notEmbedded.png | recovery of prescribed occupancy and event frequency (SI Table S8) | `EAMEET_v1/validate_occupancy_recovery.py` |
| Figure_cs2_sensitivity_notEmbedded.png | Case Study 2 duration-assumption sensitivity (SI Table S14) | `case study/cs2_sensitivity.py` |
