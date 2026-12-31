# EAMEET v1.0.4 — reproduction runbook

Release: `EAMEET_v1/version.py` (`__version__ = "1.0.4"`, 2026-12-29; v1.0.4 adds variants P and Q of Table S16 and changes no reported total). Every number, table and figure of the revised
manuscript and SI is produced by the scripts and notebooks below. Random seeds are fixed in every script; Monte Carlo
simulations that use `multiprocessing.Pool` derive per-worker seeds from a fixed base seed, so repeated runs reproduce
the reported medians and intervals exactly on the same machine (see the convergence tables for Monte Carlo precision).
The bundled component-scale leak-rate sample (`sample_leak_rate.csv`, column `gpersec`) is in g/s and is converted to
kg/h on loading (`simulations.G_PER_S_TO_KG_PER_H`).

Table and figure numbers refer to the revised SI (Tables S1a–S24, Figures S1–S16).

## 0. Environment

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r EAMEET_v1/requirements-lock.txt          # toolkit, tests and Case Study 2
pip install -r "case study/requirements-casestudy.txt"  # Case Study 1 maps and GFEI (geopandas, shapely, Pillow, kaleido)
cd EAMEET_v1 && python -m pytest -q                       # 128 tests (unit, invariance, worked examples, leak-rate units)
```

Python 3.10 or later (the lock file was produced with Python 3.13.9).

## 1. Toolkit worked examples and validation of the sampling routines

```bash
cd EAMEET_v1
python worked_examples_merging.py        # Tables S1b, S1c -> validation_outputs/worked_examples_*.csv|md
python validate_occupancy_recovery.py    # Table S8 -> validation_outputs/occupancy_recovery.csv|png
python validate_simulation.py            # Section S8 robustness and +10 % sensitivities (printed)
python figure_s5_duration_workflow.py    # Figure S5 -> ../docs/figures/FigureS5_duration_workflow.{png,pdf,svg}
python ../docs/figures/make_figure_s6.py # Figure S6 (run from docs/figures) -> Figure_S6_type1_workflow.svg
```

## 2. Case Study 1 (Carbon Mapper, Permian Basin, 2024)

Inputs (in `case study/`): `CM_sources.json`, `CM_plumes.csv` (Carbon Mapper portal download, study polygon,
1 Jan–31 Dec 2024), `shapefiles/`, GFEI v3.0 NetCDF files. Run in this order:

```bash
cd "case study"
python cs1_build_events.py                  # sector filter, all platforms -> CM_emissions_observation.csv, CM_emission_events.csv
jupyter nbconvert --to notebook --execute --inplace Case_study_No1.ipynb
#   occupancy model and joint ensemble (seed 2024, 10,000 iterations; sensitivities seed 7, 2,000; convergence seed 11)
#   -> total_emissions.csv, cs1_outputs/: source occupancy (Table S9, Figure S12), POD sensitivity (Table S10),
#      pooled vs own rates (Table S11), dependence tests (Table S12), convergence (Table S19)
python cs1_joint_ensemble.py                # headline 1.68 Tg [1.52, 1.87] -> cs1_basin_total_ensemble.npy,
                                            # cs1_outputs/cs1_headline_draws.npz, cs1_dependence_tests.* (Table S12),
                                            # cs1_structural_sensitivity.* (Table S13)
python cs1_detection_counts.py              # contribution by number of detection dates (SI Section S9)
                                            # -> cs1_outputs/cs1_detection_count_contribution.{csv,md}
python cs1_gfei_domain.py                   # geopandas -> cs1_outputs/cs1_gfei_domain_alignment.{csv,md}
python cs1_figures.py                       # geopandas; needs the two steps above -> GFEI.png, EAMEET_emissions_estimation.png,
                                            # CM_vs_GFEI.png, cs1_outputs/cs1_basin_comparison.csv
python cs1_figure5_composite.py             # Figure 5 -> cs1_outputs/Figure5_revised_composite.png
python cs1_figure4.py <Figure 4b png>       # Figure 4 (panel a regenerated; panel b is the original Carbon Mapper map)
python cs1_figure_s9.py                     # Figure S9 -> cs1_outputs/FigureS9_event_example.png
```

## 3. Case Study 2 (synthetic Site A)

Input: `case study/Data_from_case_study_2.xlsx` (Tables S3–S6).

```bash
cd "case study"
jupyter nbconvert --to notebook --execute --inplace Case_study_No2.ipynb
```

The notebook builds the events (`emission_events_case_study_2.csv`), draws Figure 6 and then runs, in order:

| Script | Output | Paper |
|---|---|---|
| `cs2_joint_ensemble.py` | `cs2_outputs/cs2_joint_ensemble.{csv,md}`, `cs2_joint_headline_draws.npz`, `cs2_joint_total.npy`, `cs2_joint_convergence.csv` | Section 3.2 (511.7 t [250.3, 904.7]), Tables S16, S18 |
| `cs2_figure7.py` | `cs2_outputs/cs2_emissions_breakdown.{png,pdf,svg}` | Figure 7 |
| `cs2_sensitivity.py` | `cs2_outputs/cs2_sensitivity.{csv,md,png}` | Table S14 |
| `cs2_joint_sampling.py` | `cs2_outputs/rate_duration_pair_statistics.csv`, `cs2_joint_sampling.md`, `rate_duration_pairs.png` | Table S15, Figure S13 |
| `cs2_coverage_sweep.py` | `cs2_outputs/cs2_coverage_sweep.{csv,md,png}` | Table S17, Figure S14 |
| `cs2_figure_s7.py`, `cs2_figure_s10.py`, `cs2_sankey.py` | `cs2_outputs/cs2_figure_s7_weibull_fit.png`, `cs2_figure_s10_type1_inputs.png`, `cs2_observation_event_equipment_sankey.{html,png}` | Figures S7, S10, S11 |

Each script can also be run on its own once `emission_events_case_study_2.csv` exists; `cs2_figure7.py` needs
`cs2_joint_ensemble.py` first. The previous v1.0.2 notebook (quadrature aggregation, 804.6 t) is kept in
`case study/legacy_v1.0/` only to reproduce the earlier result.

## 4. Synthetic-truth validation (SI Section S13)

```bash
cd EAMEET_v1
python validate_annual_truth.py --reps 200 --sweep-reps 100   # seeds: 1000*scenario_index + rep; 5000 + rep; 9000 + rep
#   -> validation_outputs/annual_truth_{replicates,summary,components}.csv (Tables S20, S21, S23),
#      misspec_sweep*.csv (Table S22), coverage_sweep*.csv (Figure S16), annual_truth_validation.png (Figure S15),
#      run_metadata_<only>.json
python validate_annual_truth.py --only grid --designs fly_monthly_condpod,fly_bimonthly_condpod   # adds designs to the existing replicates
```

`validation_outputs/main1_quadrature_2026_11_30/` holds the run used for the round-2 response to main comment 1
(validation of the former quadrature equations, SI Eqs. S8–S11); `annual_truth_run.log` is the console log of the
main run.

## Computational cost (Apple M-series, 12 cores)

See `case study/cs1_outputs/cs1_mc_convergence.csv` (Table S19), `case study/cs2_outputs/cs2_joint_convergence.csv`
(Table S18) and `EAMEET_v1/validation_outputs/run_metadata_*.json`.
