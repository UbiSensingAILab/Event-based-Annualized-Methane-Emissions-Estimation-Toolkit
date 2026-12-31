# Changelog

## v1.0.4 (2026-12-29) — fourth-round revision (reviewer round 3, comments 2, 3, 4 and 6)

No change to any reported annual total or interval: the Case Study 2 headline (511.7 t [250.3, 904.7]) and variants
A–O of Table S16 reproduce exactly.

- `annualize.cms_joint_ensemble`: optional `class_mon_h`, `class_unmon_h` (monitored and unmonitored hours per event
  class) and `type1_mon_h`, `type1_unmon_h`, for sites whose technologies do not cover the same period. Defaults
  reproduce v1.0.3. Two tests added (`test_joint_ensemble.py`).
- `case study/cs2_joint_ensemble.py`: two variants in Table S16. P: the CMS record is taken to end with its last
  alarm (30 April 2024) as a sensitivity test; in the scenario the CMS operates to 31 July (comment 2). Q: the Qube MDL of 2 kg/h is read as
  the rate at which the MDL-gated POD reaches 90 % of its plateau (half-plateau rate 0.2 kg/h) instead of 50 %
  (comment 4).
- `case study/Data_from_case_study_2.xlsx`, sheet Flyover: the `survey time` of FLY-2, FLY-3 and FLY-4 (22 February,
  22 March and 5 April) contradicted their `detection time` (22 May, 22 June and 5 July). The calculations have always
  used the detection times; the survey times now equal them (comment 2; SI Table S6).
- `case study/cs1_detection_counts.py` (new; comment 3): re-runs the Case Study 1 headline ensemble (1.68 Tg
  [1.52, 1.87] reproduced) and reports the contribution of sources by number of detection dates: 540 of 629 sources
  were detected on one or two dates and contribute 1.40 Tg [1.26, 1.57], 83 % of the total
  (`cs1_outputs/cs1_detection_count_contribution.{csv,md}`).
- `docs/figures/make_figure_s6.py` (SI Figure S6): a hypothetical event detected by a technology is labelled a true
  positive (was "true negative"); the time-budget boxes state that all monitored hours are used with a component
  inventory and gap hours otherwise; the constant-POD box names the MDL-gated curve (comment 4). The simulation code
  was checked against Eq. S1 and is unchanged: an event is counted as unresolved only if every covering technology
  misses it.

## v1.0.3 release clean-up (2026-12-07; no change to any annual total or interval)

- Case Study 2: `case study/Case_study_No2.ipynb` replaces `Case_study_No2_redone.ipynb`. It keeps the event
  construction and the detection-conditioned duration of the flyover-only PRE, writes
  `emission_events_case_study_2.csv` (identical events; the unused quadrature columns `emis_point/lo/hi` are dropped)
  and Figure 6, and then runs `cs2_joint_ensemble.py`, `cs2_figure7.py` and the SI scripts. The v1.0.2 notebook
  (quadrature aggregation, 804.6 t), `Results_compare_for_case_study_No1.ipynb` (2.08 Tg bracket headline) and their
  outputs (`cs2_results_summary.csv`, `Case_study_2_results_summary.md`, `cs2_run_metadata.csv`,
  `cs2_mc_convergence.csv`, `CM_source_counts.png`) moved to `case study/legacy_v1.0/`.
- `cs2_joint_sampling.py`: no longer reads the v1.0.2 results summary; it writes the rate–duration statistics
  (Table S15) and Figure S13 only. The sampling-scheme comparison is in the joint-ensemble variants (Table S16).
- `cs2_coverage_sweep.py`: the reported site occupancy is the union of event hours (`site_level_episodes`), e.g.
  0.564 instead of 0.583 at seven months. Totals and intervals unchanged.
- `cs1_gfei_domain.py` re-run: the cohort sum of per-source medians is 1.240 Tg (was 1.577 Tg, bracket durations).
- Labels: "Eqs. S8-S11 (former Eqs. 10-13)" in `cs2_joint_ensemble.py`; `annualize_snapshot` docstring (the bracket
  default is the previous version's rule; Case Study 1 uses detection-conditioned durations with soft null bounds);
  `sample_conditional_duration` docstring (wrappers pass weekly visits); output names in the
  `validate_annual_truth.py` docstring; `cs2_figure_s7.py` docstring (Eq. S2/S3, 75 CMS-derived PREs).
- `docs/figures/make_figure_s6.py`: removed a hard-coded local output path.
- Documentation: RUNBOOK.md rewritten for v1.0.3 (run order, seeds, SI table and figure produced by each step);
  top-level and case-study READMEs updated; `docs/figures/` refreshed from the current outputs.
- Requirements: matplotlib, openpyxl, tabulate and pytest added to `requirements.txt`; tabulate, shapely, Pillow and
  kaleido pinned in `requirements-lock.txt`; new `case study/requirements-casestudy.txt`.

## v1.0.3 (2026-11-30) — third-round revision (reviewer round 2, main comment 1)

- Type 1 (below-detection) term made coherent with the observations (`simulations.py`, `annualize.py`).
  The synthetic-truth validation showed that the v1.0 Type 1 term, not the extrapolation, caused most of
  the CMS-design bias: the generic prior multiplied one component-scale rate by about 2,720 "emitting
  components" (mean hypothetical rate about 490 kg/h, a site-scale emission) and, with a flat POD of 0.9,
  assumed that 10 % of it went undetected in every hour without an alarm.
  - `simulate_below_mdl(..., n_inventory, leak_frequency)`: the number of concurrently leaking components
    of a hypothetical event is Binomial(inventory, leak frequency) and its site rate is the SUM of that many
    component-scale draws. Without an inventory the v1.0 prior is used with a `UserWarning`.
  - The component model is reset on every call (previously a `num_components` passed to one call silently
    persisted into later calls in the same process).
  - `annualize_cms` defaults: MDL-gated POD (the MDL now enters the Type 1 term), class-stratified Type 2.
    In inventory mode Type 1a covers every monitored hour (fugitive components keep leaking while other
    equipment alarms, i.e. Type 3 UEs).
  - Type 1b (`pod_correction=True`): Horvitz–Thompson correction for detectable events the CMS missed; each
    detected CMS-derived PRE with q >= MDL stands for 1/POD(q) events (missed count NB(1, POD)).
  - The Type 1 rate per monitored hour is carried into the unmonitored hours (`ue2_undetected`).
  - `pod_correction=False, pod_model="flat", type2="pooled"` and no inventory reproduce v1.0.
  - New tests: `test_type1_inventory.py`.
- `validate_annual_truth.py` rewritten: every truth scenario contains a known below-MDL fugitive population
  (300-component inventory, leak frequency 0.02, Rutherford et al. 2021 rates); the all-year 0.5 kg/h
  baseline is its own source; measurement errors are mean-preserving; v1.0 and recommended configurations
  run on identical truths; component decomposition, Wilson intervals on coverage, CI on bias, baseline
  win-rate; misspecification sweep (leak frequency x0.5 / x2, MDL x2.5, no HT correction) replaces the
  detection-model sweep; 200 replicates per cell (100 per sweep).

- Joint Monte Carlo ensemble for CMS-monitored sites (reviewer round 2, main comment 2; `annualize.py`).
  - `cms_joint_ensemble()`: every iteration draws the quantification error of every event (mean-preserving
    lognormal; `convention="halfwidth95"` reads the stated uncertainty as a 95 % half-width, `"sd"` as a relative SD;
    optional shared error `rho` within a `shared_group`, e.g. all CMS events) and its duration (CMS: lognormal
    factor; snapshot PREs: draws of the detection-conditioned duration), re-derives Type 1b and Type 2 from the
    perturbed events (events resampled with replacement within each class: occupancy and rate-duration parameter
    uncertainty), pairs the Type 1a draws by index, and sums. Total = ensemble median, interval = 2.5/97.5
    percentiles. `ht_mask` restricts the Horvitz-Thompson term to CMS-detected events; class label `None` keeps an
    event in the measured term without extrapolating it; `measured_groups` returns the measured term per group.
  - `annualize_cms(interval="joint")` is the default; `interval="quadrature"` reproduces Eqs. 10-13.
  - `simulate_below_mdl(..., return_draws=True)` appends the per-iteration draws of the unmeasured term.
  - New tests: `test_joint_ensemble.py`.
- Case Study 2 (`case study/`): `cs2_joint_ensemble.py` (headline + dependence / convention / inventory /
  structural variants, Eqs. 10-13 on the same draws, seed-replicated Monte Carlo convergence),
  `cs2_figure7.py` (Figure 7 from the ensemble draws); `cs2_sensitivity.py` and `cs2_coverage_sweep.py` now run
  the joint ensemble (flyover duration re-simulated from the detections before each cut-off; the 7/14/30-d caps,
  shorter than the 44-d detection span, are dropped); `cs2_figure_s10.py` shows the inventory model.
  Headline 511.7 t [250.3, 904.7] (previous version 804.6 t [514, 1,865]).
- Case Study 1 configuration (reviewer round 2, main comment 3; 2026-12-01).
  - `case study/cs1_joint_ensemble.py`: headline duration model `"conditional_soft"` -- detection-conditioned onset and
    cessation (Section S3) with every bracketing null detection a SOFT bound valid with the POD of its platform at the
    event rate, POD = 0.9 / (1 + (q50/Q)^2.2), q50 = 5th percentile of the rates the platform detected (GAO 44,
    Tanager-1 164, EMIT 991 kg/h); falls back to the neighbouring event of the same source or the year boundary.
    The bracket rule and hard null bounds are structural variants (`STRUCTURAL_GRID` ->
    `cs1_outputs/cs1_structural_sensitivity.{csv,md}`); `q50_scale` variants in the dependence grid; refit=False now
    fits the median sampled durations and `propagate` concerns rate errors only. Headline 1.68 Tg [1.52, 1.87]
    (previously 2.08 [1.92, 2.29] with the bracket rule).
  - `annualize_snapshot(..., null_pod_fn=)`: null detections valid with the survey POD at the event rate.
  - `validate_annual_truth.py`: snapshot designs `fly_monthly_condpod` / `fly_bimonthly_condpod`; `--designs` re-runs a
    subset of the grid and keeps the other rows; docstring POD formula corrected to the implemented
    0.9 / (1 + exp(-2.2 log10(Q/MDL))).
  - `cs1_figures.py`: Figure 5c marks the medians of the structural variants; `cs1_basin_comparison.csv` gains the
    structural range and its ratio to GFEI.
- Documentation of the implementation (reviewer round 2, main comment 4; 2026-12-01): `worked_examples_merging.py`
  adds an invariance check through the full converter (merge order, duplicate, split, all permutations) and writes
  `worked_examples_{subintervals,invariance}.csv` (SI S2.2, Tables S1a-S1c); `figure_s5_duration_workflow.py` draws
  the implemented duration workflow (`docs/figures/FigureS5_duration_workflow.png`); `case study/cs1_figure_s9.py`
  draws Figure S9 from the released tables (the two EMIT detections form one merged PRE).
- Minor comments (reviewer round 2; 2026-12-01): `annualize.site_level_episodes()` merges concurrent events into
  site-level episodes (union duration, summed mass) so a single site-level renewal process uses the union occupancy
  (Case Study 2: 2,881 h, 0.564, instead of the summed 2,981 h, 0.583); `utils.probability_of_detection` warns when a
  wind-dependent logistic POD curve gives POD > 0.05 at zero rate (the published fits for Qube, Sensirion and
  Project Canary: 0.58, 0.58, 0.84; valid only over the tested release rates; not used in the case studies or the
  validation). Sensirion wind curve corrected to the published METEC ADED 2023 fit (-0.308, 0.833; was -6.41, 0.505)
  and the Project Canary constant MDL to the published 0.5 kg/h (was 0.2), per the MiQ compatibility assessments.
- `validate_annual_truth.py`: recommended configurations use the joint ensemble; `cms_*_rec_quad` twins keep
  Eqs. 10-13 on the same truths; `bias_of_mean_pct` reported alongside the bias of the median.

## v1.0.2 (2026-10-11) — second-round revision (reviewer comments 5–7)

- `simulations.py` (unit fix, 2026-10-11, before release): the bundled component-scale leak-rate
  sample `sample_leak_rate.csv` (Rutherford et al., 2021; column `gpersec`) is stored in g/s, but the
  Type 1 simulation integrates rate x duration with durations in hours and reports kg, i.e. it needs
  kg/h. The values were sampled unconverted, so the Type 1 (below-MDL) term was 3.6 times too small in
  every earlier result. `_load_leak_data()` now converts the bundled file (`G_PER_S_TO_KG_PER_H = 3.6`),
  user-supplied `leak_data` is kg/h by default and `simulate_below_mdl(..., leak_units="g/s")` converts
  other inputs; the dashboard no longer converts uploaded kg/h rates to g/s. New tests:
  `test_leak_rate_units.py`. Case Study 2 (Type 1 term 19.9 -> 71.7 t), its sensitivity, joint-sampling
  and coverage sweeps, and the synthetic-truth validation were re-run.
- `emission_event_converter.py`: the observations merged into an event are now combined by a
  time-weighted, scale-aware integration (`integrate_event`, `resolve_rate_at`): the event bound is
  split at the start/end of every measured-interval observation; within each sub-interval replicates
  of the same feature are combined by the chosen operation, distinct features at the same scale are
  summed, and a coarser-scale measurement is combined with (never added to) the finer-scale aggregate.
  Event quantity = sum(rate_i x dt_i); resolved rate = quantity / duration. Exact duplicate records are
  collapsed; consecutive pieces of one measured record (same feature and technology, end == start) are
  merged. The result no longer depends on the merge order. New optional column mappings
  `observation_scale` (component / equipment / site) and `feature`. New tests:
  `test_event_integration.py` (worked examples, duplicate/splitting/order invariance).
- `annualize.py` (new): the Case Study 2 (CMS) and Case Study 1 (snapshot) site pipelines as functions.
- `validate_annual_truth.py` (new): synthetic-truth validation harness (full-year hidden histories,
  simulated observations, blind EAMEET estimation, bias / error / 95 %-interval coverage against a
  persistence-weighted mean-rate baseline; coverage-length and detection-model sweeps).
- `worked_examples_merging.py` (new): SI Section S2.1 worked examples.
- Case Study 1 GFEI comparison (2026-10-20): `case study/cs1_gfei.py` loads the GFEI v3.0 oil and gas sector files
  (Oil_All + Gas_All) and the GFEI v1.0 per-sector relative standard deviations (v3.0 ships no uncertainty layer);
  `cs1_gfei_domain.py`, `cs1_figures.py` and `Results_compare_for_case_study_No1.ipynb` use them. Totals are unchanged
  inside the study polygon (no coal); the relative uncertainty of the polygon total is 0.46 (was 0.40).
- Case Study 1 (`case study/cs1_joint_ensemble.py`, new, 2026-10-19; reviewer comment 1): the cohort total is
  computed by one joint Monte Carlo ensemble in which plume quantification errors (mean-preserving lognormal from
  the reported uncertainty, optionally shared within (platform, day) and/or by a platform-wide bias), event rates,
  optionally detection-conditioned event durations, the bootstrap-refit Weibull UE distributions (refit to the
  iteration's SAMPLED rates), occupancy posteriors and renewal UE draws are all sampled before PRE + UE are summed
  over sources; central estimate and 95 % interval = percentiles of the ensemble of totals. Dependence tests
  (variants A-J) in `cs1_outputs/cs1_dependence_tests.{csv,md}`; the ensemble runs in parallel (16 seeded chunks,
  ~40 s for 10,000 iterations). `Results_compare_for_case_study_No1.ipynb`: the root-mean-square combination of the
  PRE bound and the UE uncertainty and the sum-of-bounds cells were removed; GFEI uncertainty is aggregated as the
  emission-weighted mean of the per-cell relative standard deviations (fully correlated cells) instead of their RMS.
- Case Study 1 (`case study/cs1_build_events.py`, `Case_study_No1.ipynb`): oil-and-gas (IPCC 1B2)
  sector filter; all three Carbon Mapper platforms (the earlier plume-identifier parsing dropped every
  Tanager-1 plume); unquantified plumes counted and dropped; events rebuilt with the toolkit;
  preferential-sampling bound (source-specific UE rates, no extrapolation); Monte Carlo convergence
  and cost. `cs1_gfei_domain.py`: GFEI totals over aligned domains.
- Case Study 2: `cs2_coverage_sweep.py` (monitored-period length 1–7 months; MC convergence and cost);
  notebook, `cs2_sensitivity.py` and `cs2_joint_sampling.py` re-run with the v1.0.2 merge.

## v1.0.1 (2026-10-10) — first-round revision

- Detection-conditioned PRE duration model (`sample_conditional_duration`), per-visit null-repair
  rate, soft null-detection bounds; alternating-renewal Type 2 simulation calibrated to occupancy;
  coverage-schedule time budget and symmetric clock of the Type 1 simulation; MDL/POD separation and
  opt-in MDL-gated POD; paired / class-stratified sampling; occupancy from detection records
  (`occupancy.py`).

## v1.0.0 — original submission
