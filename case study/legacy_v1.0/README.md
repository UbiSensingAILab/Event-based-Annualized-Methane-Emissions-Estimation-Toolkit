# Legacy v1.0 / v1.0.2 notebooks (superseded)

These files reproduce results of the previous manuscript version only. They are **not** used for any number,
table or figure of the revised paper.

| File | What it did | Superseded by |
|---|---|---|
| `Case_study_No2_redone.ipynb` | Case Study 2 with component medians summed and bounds combined in quadrature (former Eqs. 10–13, now SI Eqs. S8–S11), the generic v1.0 below-MDL prior and pooled Type 2 sampling: 804.6 t [514.3, 1,864.8] | `../Case_study_No2.ipynb` and `../cs2_joint_ensemble.py` (joint Monte Carlo ensemble, 511.7 t [250.3, 904.7]) |
| `cs2_outputs/cs2_results_summary.csv`, `Case_study_2_results_summary.md`, `cs2_run_metadata.csv` | outputs of the notebook above | `../cs2_outputs/cs2_joint_ensemble.{csv,md}` |
| `cs2_outputs/cs2_mc_convergence.csv` | Monte Carlo convergence of the v1.0 pipeline | `../cs2_outputs/cs2_joint_convergence.csv` |
| `Results_compare_for_case_study_No1.ipynb`, `CM_source_counts.png` | Case Study 1 basin comparison with the bracket-duration headline (2.08 Tg) | `../cs1_figures.py`, `../cs1_figure5_composite.py` (1.68 Tg [1.52, 1.87]) |

To run them, copy them back into `case study/`; they read the input files of that folder by relative path and
write figures with the same names as the current scripts (`GFEI.png`, `CM_vs_GFEI.png`,
`EAMEET_emissions_estimation.png`, `cs2_outputs/cs2_emissions_breakdown.png`), which they would overwrite.
