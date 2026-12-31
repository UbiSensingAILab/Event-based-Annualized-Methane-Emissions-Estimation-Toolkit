# Case Studies

This folder reproduces the two case studies of Gao et al. (under review), "An event-based annualized methane emission
estimation methodology for upstream oil and gas facilities", with EAMEET v1.0.4 (`../EAMEET_v1`). Every annual total is
the median and 2.5th/97.5th percentiles of one joint Monte Carlo ensemble (Section 2.3.4 of the paper, Eqs. 10–13);
component medians and bounds are never summed. The full run order, with seeds and the SI table and figure produced by
each step, is in `../EAMEET_v1/RUNBOOK.md`.

## Contents

```
case study/
├── Case_study_No1.ipynb             # Case Study 1: occupancy model, joint ensemble, sensitivities, convergence
├── cs1_build_events.py              # Carbon Mapper download -> observations and events (sector filter, all platforms)
├── cs1_joint_ensemble.py            # Case Study 1 ensemble engine, headline, dependence (Table S12) and structural (Table S13) tests
├── cs1_detection_counts.py          # contribution of sources by number of detection dates (SI Section S9)
├── cs1_gfei.py, cs1_gfei_domain.py  # GFEI v3.0 totals, uncertainty and domain alignment
├── cs1_figures.py, cs1_figure5_composite.py, cs1_figure4.py, cs1_figure_s9.py   # Figures 4, 5 and S9
├── cs1_outputs/                     # Case Study 1 tables and figures
├── Case_study_No2.ipynb             # Case Study 2: events, Figure 6, then runs the cs2_*.py scripts below
├── cs2_joint_ensemble.py            # Case Study 2 joint ensemble (headline, Tables S16, S18)
├── cs2_figure7.py                   # Figure 7
├── cs2_sensitivity.py               # Table S14
├── cs2_joint_sampling.py            # Table S15, Figure S13
├── cs2_coverage_sweep.py            # Table S17, Figure S14
├── cs2_figure_s7.py, cs2_figure_s10.py, cs2_sankey.py   # Figures S7, S10, S11
├── cs2_outputs/                     # Case Study 2 tables and figures
├── legacy_v1.0/                     # superseded notebooks of the previous version (not used in the paper)
├── requirements-casestudy.txt       # extra packages for the maps and figure composites
└── input data (below)
```

## Case Study 1: Carbon Mapper, Permian Basin, 2024

3,792 Carbon Mapper observations (1,321 quantified plumes from GAO, Tanager-1 and EMIT, and 2,471 null detections) of
629 oil and gas sources are converted into events. PRE durations are sampled from the detection-conditioned model with
every null detection a soft bound valid with the POD of its platform at the event's rate; the occupancy of each source
comes from its detection record (`../EAMEET_v1/occupancy.py`); unobserved hours are filled with the alternating renewal
process. Result: **1.68 Tg CH₄ [1.52, 1.87]** for the detected-source cohort (not a complete inventory of the area),
compared with GFEI v3.0 (0.95 Tg over the study polygon).

Run order (from this folder):

```bash
python cs1_build_events.py
jupyter nbconvert --to notebook --execute --inplace Case_study_No1.ipynb
python cs1_joint_ensemble.py
python cs1_gfei_domain.py        # needs geopandas
python cs1_figures.py            # needs geopandas and the two steps above
python cs1_figure5_composite.py
python cs1_figure_s9.py
```

Input files:
- **`CM_sources.json`**, **`CM_plumes.csv`**: Carbon Mapper portal download for the study polygon, 1 January–31 December
  2024 (source locations and plume emission rates with their reported 1σ uncertainties).
- **`CM_emissions_observation.csv`**, **`CM_emission_events.csv`**: observations (detections and null detections) and
  events written by `cs1_build_events.py`.
- **`Global_Fuel_Exploitation_Inventory_v3_2020_{Oil,Gas}_All.nc`**: GFEI v3.0 (2020) oil and gas sector emissions
  (IPCC 1B2; Scarpelli et al., 2025), Mg a⁻¹ km⁻² on the 0.1° grid, converted to kg per cell with the `area` variable.
  These two files are about 100 MB each and are not stored in git; download them into this folder (see the repository README).
- **`Global_Fuel_Exploitation_Inventory_{Oil,Gas}_All_rsd.nc`**: per-cell relative standard deviations of GFEI v1.0
  (Scarpelli et al., 2020), applied to the v3.0 sector emissions because v3.0 ships no uncertainty layer (`cs1_gfei.py`).
- **`shapefiles/`**: Permian Basin study area and state boundaries (NAD27).

Outputs: `total_emissions.csv` (per-source medians and intervals), `cs1_basin_total_ensemble.npy` (ensemble of basin
totals), `cs1_outputs/` (tables S9–S13 and S19, Figure 5 panels, Figure S9).

## Case Study 2: synthetic site with CMS, flyover, OGI and operational records

107 synthetic observations of Site A (`Data_from_case_study_2.xlsx`; SI Tables S3–S6) are merged into 86 events
(75 CMS-derived PREs, one flyover-only PRE, 10 REs). The site is monitored from 1 January to 31 July 2024. The annual
total combines the measured events, the Type 1 term (inventory-based below-MDL components with the MDL-gated Qube POD,
MDL 2 kg/h, plus the Horvitz–Thompson correction for missed CMS detections) and the Type 2 term (one renewal process per
event class for 1 August–31 December). Result: **511.7 t CH₄ [250.3, 904.7]** (ensemble mean 522.6 t).

The CMS, OGI and operational records end in April; the three positive flyovers are on 22 May, 22 June and 5 July. The
synthetic scenario has the CMS operating from 1 January to 31 July. Table S16 reports the
alternatives: flyover class not extrapolated (variant O, 323.2 t), CMS record ending with its last alarm on 30 April
(variant P, 551.8 t) and the Qube MDL read as the rate of 90 % of the POD plateau (variant Q, 507.3 t).

```bash
jupyter nbconvert --to notebook --execute --inplace Case_study_No2.ipynb
```

The notebook writes `emission_events_case_study_2.csv` (the input of every `cs2_*.py` script) and Figure 6
(`cs2_outputs/cs2_distributions.png`), then runs the scripts listed above. Each script can be run on its own once the
event file exists; `cs2_figure7.py` needs `cs2_joint_ensemble.py` first.

## Shared data files

The component-scale leak-rate sample (`sample_leak_rate.csv`, Rutherford et al., 2021; g/s, converted to kg/h by the
toolkit) and the wind file (`weather_permian.nc`) are in `../EAMEET_v1/`. Neither case study uses the wind file: the
Case Study 2 POD is the MDL-gated curve without wind dependence.

## Dependencies

`../EAMEET_v1/requirements-lock.txt` (exact versions of the revision runs) plus `requirements-casestudy.txt`
(geopandas, shapely and netCDF4 for the Case Study 1 maps; Pillow for figure composites; kaleido for the Sankey PNG).
The scripts import the toolkit modules from `../EAMEET_v1` by relative path.

## Event classes

1. **Resolved events (RE)**: rate and duration both measured (operational records).
2. **Partially resolved events (PRE)**: rate measured, duration inferred (CMS start/end with a 0.5–2× uncertainty, or
   the detection-conditioned duration between null detections).
3. **Unresolved events (UE)**: not observed; Type 1 during monitored periods (below the detection limit or missed),
   Type 2 during unmonitored periods (extrapolated).

## Citation

Gao, M., Ashena, Z., Liang, S. H. L., Li, M. E., Kiaei, S., & Saeedi, S. An event-based annualized methane emission
estimation methodology for upstream oil and gas facilities (under review; DOI to be added).
