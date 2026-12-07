"""
Synthetic-truth validation of EAMEET annual estimates (SI Section S13; reviewer round 1 comment 7, round 2
main comment 1).

Full-year emission histories with KNOWN integrated mass are generated for a synthetic site, observations are
simulated from them with specified sampling and detection behaviour, and EAMEET is run on the observations
alone (it never sees the hidden history). Bias, error and empirical 95 %-interval coverage (with Wilson
binomial intervals) are reported against a simple baseline (persistence-weighted mean-rate annualization).

Truth (3 equipment units per site; year 2024). Every scenario contains
  * a below-MDL fugitive population: an inventory of 300 components (100 per unit), each leaking all year with
    probability 0.02 at a rate drawn from the component-scale sample of Rutherford et al. (2021) bundled with
    the toolkit (median 0.018 kg/h, mean 0.18 kg/h); on average 6 leaking components, about 1 kg/h in total;
plus one of five event processes:
  persistent     one long leak per unit (onset uniform in the year, duration median 60 d, rate median 15 kg/h)
  intermittent   Poisson arrivals (25 per year) of short, large events (median 6 h, median 150 kg/h) over a
                 0.5 kg/h all-year baseline source on Unit-1
  seasonal       as 'intermittent', with the arrival intensity and the rates modulated (+/- 80 %) by a winter-
                 peaking annual cycle
  concurrent     three independent alternating-renewal units with heavy overlap (occupancy 0.4 each)
  renewal        one unit, alternating renewal with Weibull durations and lognormal rates (the model assumed by
                 the Type 2 extrapolation)

Observation designs
  CMS: every true episode of a unit (overlapping events of one unit merged) and every leaking fugitive component
  is detected with POD(Q) = 0.9 / (1 + exp(-2.2 log10(Q/MDL))), MDL 2 kg/h; its rate is reported with a mean-preserving
  lognormal error (CV 40 %) and its duration with a mean-preserving lognormal error whose 95 % range is about 0.5-2x.
  Snapshot: the site rate at the survey instant is detected with the same POD form (MDL 10 kg/h) and reported
  with a mean-preserving 25 % error; a miss is a null detection. Survey phase is random.

Estimator configurations
  cms_full_v10 / cms_campaign_v10     EAMEET v1.0 defaults as used in the first revision: flat POD 0.9 (the MDL
                                      does not enter), generic component prior (about 2,720 emitting components
                                      per hypothetical Type 1 event), pooled independent Type 2 sampling.
  cms_full_rec / cms_campaign_rec     recommended (v1.0.3): MDL-gated POD at the technology MDL; Type 1a leaking
                                      components from the site inventory (300 components, leak frequency 0.02);
                                      Type 1b Horvitz-Thompson correction for missed detectable events; the
                                      Type 1 rate carried into the unmonitored hours; class-stratified Type 2
                                      (one renewal process per source).
  cms_campaign_rec_pooled             recommended Type 1, pooled Type 2 (isolates the Type 2 sampling choice).
  fly_*_bracket                       snapshot pipeline of Case Study 1 with the null-detection bracket duration.
  fly_*_cond                          snapshot pipeline with the detection-conditioned duration (Section S3),
                                      every null detection a soft bound valid with a flat POD of 0.9.
  fly_*_condpod                       as fly_*_cond, each null valid with the survey POD at the event rate
                                      (platform-aware soft bounds, the Case Study 1 headline configuration).
  CMS campaign = monitored 1 January - 31 July, extrapolated 1 August - 31 December (Case Study 2 design).

Sweeps
  misspecification  recommended configuration with the leak frequency halved / doubled (leaking count x0.5 / x2)
                    and the MDL assumed 2.5x too high, for the renewal and intermittent scenarios.
  coverage          recommended configuration, CMS monitored for 1-12 months and the rest extrapolated.

Usage:  python validate_annual_truth.py [--reps 200] [--sweep-reps 100] [--mc 1000] [--quick]
                                        [--only all|grid|misspec|coverage|summarize]
Outputs (validation_outputs/): annual_truth_replicates.csv, annual_truth_summary.csv,
         annual_truth_components.csv, misspec_sweep_replicates.csv, misspec_sweep.csv,
         coverage_sweep_replicates.csv, coverage_sweep.csv, annual_truth_validation.png, coverage_sweep.png,
         run_metadata_<only>.json (e.g. run_metadata_all.json, run_metadata_grid.json)
"""
import argparse, json, math, os, platform, sys, time
import multiprocessing as mp
try:
    mp.set_start_method("fork", force=True)
except RuntimeError:
    pass
import warnings
import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from emission_event_converter import convert_to_emission_event_model
from annualize import annualize_cms, annualize_snapshot, HOURS
from version import __version__

warnings.filterwarnings("ignore", message="simulate_below_mdl: no site component inventory")

Y0, Y1 = pd.Timestamp("2024-01-01"), pd.Timestamp("2025-01-01")
YEAR_H = HOURS(Y0, Y1)
MON_END_CAMPAIGN = HOURS(Y0, "2024-08-01")
UNITS = ["Unit-1", "Unit-2", "Unit-3"]
CMS_MDL, FLY_MDL, PLATEAU, K = 2.0, 10.0, 0.9, 2.2
INVENTORY_PER_UNIT, LEAK_FREQ = 100, 0.02
N_INVENTORY = INVENTORY_PER_UNIT * len(UNITS)
COMPONENT_RATES = pd.read_csv(os.path.join(HERE, "sample_leak_rate.csv"))["gpersec"].to_numpy(float) * 3.6


def pod(q, mdl):
    q = max(float(q), 1e-9)
    return PLATEAU / (1.0 + np.exp(-K * np.log10(q / mdl)))


# ------------------------------------------------------------------ truth generators -> list of (source, start_h, end_h, rate)
def _renewal_unit(rng, unit, occupancy, dur_shape, dur_scale, rate_med, rate_sig, total_h=YEAR_H, rate_mod=None):
    mean_d = dur_scale * math.gamma(1 + 1 / dur_shape)
    mean_g = mean_d * (1 - occupancy) / occupancy
    t, out = -rng.exponential(mean_g), []
    while t < total_h:
        t += rng.exponential(mean_g)
        d = dur_scale * rng.weibull(dur_shape)
        if t >= total_h:
            break
        q = rate_med * np.exp(rng.normal(0, rate_sig)) * (rate_mod(t) if rate_mod else 1.0)
        out.append((unit, max(t, 0.0), min(t + d, total_h), q)); t += d
    return out


def truth_persistent(rng):
    ev = []
    for u in UNITS:
        s = rng.uniform(0, YEAR_H); d = 24 * 60 * np.exp(rng.normal(0, 0.6))
        ev.append((u, s, min(s + d, YEAR_H), 15 * np.exp(rng.normal(0, 0.8))))
    return ev


def _poisson_events(rng, lam_per_year, intensity=None, rate_mod=None):
    ev, t = [], 0.0
    lam_h = lam_per_year / YEAR_H
    lam_max = lam_h * 1.8
    while True:                                       # thinning for a time-varying intensity
        t += rng.exponential(1 / lam_max)
        if t >= YEAR_H:
            break
        if intensity is not None and rng.random() > intensity(t) / 1.8:
            continue
        d = 6 * np.exp(rng.normal(0, 1.0)); q = 150 * np.exp(rng.normal(0, 1.0)) * (rate_mod(t) if rate_mod else 1.0)
        ev.append((UNITS[rng.integers(3)], t, min(t + d, YEAR_H), q))
    return ev


# The 0.5 kg/h baseline is a separate source (a CMS resolves the large events above it; merging it with them into
# one year-long episode would make the detection of all Unit-1 events hinge on a single draw).
def truth_intermittent(rng):
    return [("Unit-1/base", 0.0, YEAR_H, 0.5)] + _poisson_events(rng, 25)


def truth_seasonal(rng):
    season = lambda t: 1 + 0.8 * np.cos(2 * np.pi * (t - 15 * 24) / YEAR_H)   # peak mid-January
    return [("Unit-1/base", 0.0, YEAR_H, 0.5)] + _poisson_events(rng, 25, intensity=season, rate_mod=season)


def truth_concurrent(rng):
    ev = []
    for u in UNITS:
        ev += _renewal_unit(rng, u, 0.4, 0.7, 20.0, 20.0, 0.9)
    return ev


def truth_renewal(rng):
    return _renewal_unit(rng, "Unit-1", 0.3, 0.6, 15.0, 20.0, 1.0)


SCENARIOS = {"persistent": truth_persistent, "intermittent": truth_intermittent, "seasonal": truth_seasonal,
             "concurrent": truth_concurrent, "renewal": truth_renewal}


def fugitives(rng):
    """Below-MDL fugitive population: each inventory component leaks all year with probability LEAK_FREQ."""
    out = []
    for u in UNITS:
        n = rng.binomial(INVENTORY_PER_UNIT, LEAK_FREQ)
        for j in range(n):
            out.append((f"{u}/F{j}", 0.0, YEAR_H, float(COMPONENT_RATES[rng.integers(COMPONENT_RATES.size)])))
    return out


def make_truth(scenario, rng):
    return SCENARIOS[scenario](rng) + fugitives(rng)


def mass_in(ev, a=0.0, b=YEAR_H):
    return float(sum(max(0.0, min(e, b) - max(s, a)) * q for _, s, e, q in ev))


def site_rate_at(ev, t):
    return float(sum(q for _, s, e, q in ev if s <= t < e))


# ------------------------------------------------------------------ observation models
def _mp_lognormal(rng, sig):
    """Mean-preserving lognormal error factor (E = 1): measurements are unbiased but noisy."""
    return float(np.exp(rng.normal(-0.5 * sig * sig, sig)))


def observe_cms(ev, rng, mon_start_h, mon_end_h, rate_cv=0.40, dur_sig=np.log(2) / 1.96):
    """CMS alarms inside [mon_start_h, mon_end_h). Overlapping events of one unit are one episode (time-weighted
    rate); each leaking fugitive component is its own source. Each episode is detected with POD(Q), its rate is
    reported with a lognormal error (CV rate_cv) and its duration with a lognormal error."""
    rows = []
    sources = sorted({s for s, *_ in ev})
    for u in sources:
        iv = sorted([(max(s, mon_start_h), min(e, mon_end_h), q) for uu, s, e, q in ev if uu == u and e > mon_start_h and s < mon_end_h])
        merged = []
        for s, e, q in iv:
            if merged and s < merged[-1][1]:
                ps, pe, pq = merged[-1]; ne = max(pe, e)
                merged[-1] = (ps, ne, (pq * (pe - ps) + q * (e - s)) / (ne - ps))
            else:
                merged.append((s, e, q))
        for n, (s, e, q) in enumerate(merged):
            if e - s <= 0 or rng.random() > pod(q, CMS_MDL):
                continue
            q_rep = q * _mp_lognormal(rng, np.sqrt(np.log(1 + rate_cv ** 2)))
            d_rep = (e - s) * _mp_lognormal(rng, dur_sig)
            st = Y0 + pd.Timedelta(hours=s); en = min(st + pd.Timedelta(hours=d_rep), Y0 + pd.Timedelta(hours=mon_end_h))
            if en <= st:
                en = st + pd.Timedelta(minutes=5)
            rows.append(dict(id=f"{u}-CMS-{n}", source=u, rate=q_rep, unc=0.4 * q_rep, start=st, end=en, time=st,
                             obs_type="cms", scale="equipment", feature=u))
    return pd.DataFrame(rows)


def observe_snapshot(ev, rng, every_days, rate_cv=0.25):
    rows, k, m = [], 0, 0
    t = rng.uniform(0, every_days * 24)               # random phase of the survey schedule
    n = 0
    while t < YEAR_H:
        q = site_rate_at(ev, t); m += 1
        ts = Y0 + pd.Timedelta(hours=t)
        if q > 0 and rng.random() < pod(q, FLY_MDL):
            k += 1
            q_rep = q * _mp_lognormal(rng, np.sqrt(np.log(1 + rate_cv ** 2)))
            rows.append(dict(id=f"FLY-{n}", source="Site", rate=q_rep, unc=rate_cv * q_rep, start=None, end=None,
                             time=ts, obs_type="flyover", scale="site", feature="Site"))
        else:
            rows.append(dict(id=f"NULL-{n}", source="Site", rate=0.0, unc=0.0, start=None, end=None, time=ts,
                             obs_type="flyover", scale="site", feature="Site"))
        t += every_days * 24; n += 1
    return pd.DataFrame(rows), k, m


MAPPING = {"id": "id", "rate": "rate", "source": "source", "uncertainties": "unc", "start_time": "start",
           "end_time": "end", "time": "time", "observation_type": "obs_type", "observation_scale": "scale",
           "feature": "feature"}


# ------------------------------------------------------------------ estimator configurations (blind: observations only)
V10 = dict(technology="Qube", pod_model="flat", type2="pooled", pod_correction=False,
           interval="quadrature")   # generic prior (no inventory), component medians + quadrature (Eqs. 10-13)
REC = dict(technology="Qube", pod_model="mdl_gated", type2="by_class", n_inventory=N_INVENTORY, leak_frequency=LEAK_FREQ,
           interval="joint", convention="sd")   # joint ensemble; the truth rate error is a 40 % CV (SD)

DESIGNS = {
    "cms_full_v10": dict(kind="cms", mon=(0.0, YEAR_H), kw=V10),
    "cms_full_rec": dict(kind="cms", mon=(0.0, YEAR_H), kw=REC),
    "cms_campaign_v10": dict(kind="cms", mon=(0.0, MON_END_CAMPAIGN), kw=V10),
    "cms_campaign_rec": dict(kind="cms", mon=(0.0, MON_END_CAMPAIGN), kw=REC),
    "cms_campaign_rec_pooled": dict(kind="cms", mon=(0.0, MON_END_CAMPAIGN), kw={**REC, "type2": "pooled"}),
    "cms_full_rec_quad": dict(kind="cms", mon=(0.0, YEAR_H), kw={**REC, "interval": "quadrature"}),
    "cms_campaign_rec_quad": dict(kind="cms", mon=(0.0, MON_END_CAMPAIGN), kw={**REC, "interval": "quadrature"}),
    "fly_monthly_bracket": dict(kind="fly", every=30.0, duration_model="bracket"),
    "fly_bimonthly_bracket": dict(kind="fly", every=61.0, duration_model="bracket"),
    "fly_monthly_cond": dict(kind="fly", every=30.0, duration_model="conditional"),
    "fly_bimonthly_cond": dict(kind="fly", every=61.0, duration_model="conditional"),
    # null detections as soft bounds valid with the survey POD at the event rate (Case Study 1 headline, round 3)
    "fly_monthly_condpod": dict(kind="fly", every=30.0, duration_model="conditional", rate_pod=True),
    "fly_bimonthly_condpod": dict(kind="fly", every=61.0, duration_model="conditional", rate_pod=True),
}

MISSPEC = {
    "recommended (inventory and MDL correct)": REC,
    "leak frequency x0.5": {**REC, "leak_frequency": LEAK_FREQ / 2},
    "leak frequency x2": {**REC, "leak_frequency": LEAK_FREQ * 2},
    "MDL assumed 2.5x too high (5 kg/h)": {**REC, "technology": "define_technology", "mdl_define": 5.0, "pod_define": 0.9},
    "no Horvitz-Thompson correction (Type 1a only)": {**REC, "pod_correction": False},
    "v1.0 defaults": V10,
}


def estimate_cms(obs, mon_start_h, mon_end_h, seed, mc=1000, **kw):
    ms, me = Y0 + pd.Timedelta(hours=mon_start_h), Y0 + pd.Timedelta(hours=mon_end_h)
    if len(obs) == 0:
        events = pd.DataFrame(columns=["rate", "duration", "quantity", "startTime", "endTime", "sourceLocation"])
    else:
        events = convert_to_emission_event_model(obs, MAPPING, time_column="time", emission_characteristics="intermittent")
    r = annualize_cms(events, ms, me, Y0, Y1, mc_type1=mc, mc_type2=mc, seed=seed, **kw)
    mass_obs = float((events["rate"] * events["duration"]).sum()) if len(events) else 0.0
    r["baseline"] = mass_obs / (mon_end_h - mon_start_h) * YEAR_H
    return r


def estimate_snapshot(obs, k, m, seed, duration_model="bracket", n_outer=1000, rate_pod=False):
    det = obs[obs.rate > 0]
    base = (det.rate.mean() * (k / m) * YEAR_H) if k > 0 else 0.0
    if k == 0:
        return dict(total=0.0, total_lo=0.0, total_hi=0.0, pre=0.0, ue=0.0, baseline=0.0, n_events=0, seconds=0.0)
    events = convert_to_emission_event_model(obs, MAPPING, time_column="time", emission_characteristics="intermittent")
    r = annualize_snapshot(events, obs, Y0, Y1, k, m, duration_model=duration_model, n_outer=n_outer, seed=seed,
                           null_pod_fn=(lambda q: pod(q, FLY_MDL)) if rate_pod else None)
    r["baseline"] = base
    return r


def _row(truth, r, **extra):
    lo, hi = r["total_lo"], r["total_hi"]
    return dict(**extra, truth_t=truth / 1e3, est_t=r["total"] / 1e3, est_mean_t=r.get("total_mean", r["total"]) / 1e3,
                lo_t=lo / 1e3, hi_t=hi / 1e3,
                baseline_t=r["baseline"] / 1e3, covered=bool(lo <= truth <= hi),
                truth_below=bool(truth < lo), truth_above=bool(truth > hi),
                rel_err=(r["total"] - truth) / truth, rel_err_baseline=(r["baseline"] - truth) / truth,
                rel_width=(hi - lo) / truth, n_events=r.get("n_events", np.nan))


def run_replicate(scenario, design, rep, mc=1000):
    rng = np.random.default_rng(1000 * list(SCENARIOS).index(scenario) + rep)   # same truth for every design
    ev = make_truth(scenario, rng); truth = mass_in(ev)
    d = DESIGNS[design]; t0 = time.time()
    if d["kind"] == "cms":
        ms, me = d["mon"]
        obs = observe_cms(ev, rng, ms, me)
        r = estimate_cms(obs, ms, me, seed=rep, mc=mc, **d["kw"])
        fug = [e for e in ev if "/F" in e[0]]
        out = _row(truth, r, scenario=scenario, design=design, rep=rep, n_obs=len(obs),
                   measured_t=r["measured"] / 1e3, ue1_t=r["ue1"] / 1e3, ue2_t=r["ue2"] / 1e3,
                   ue1a_t=r.get("ue1a", r["ue1"]) / 1e3, ue1b_t=r.get("ue1b", 0.0) / 1e3,
                   ue2_undetected_t=r.get("ue2_undetected", 0.0) / 1e3,
                   truth_mon_t=mass_in(ev, ms, me) / 1e3, truth_unmon_t=mass_in(ev, me, YEAR_H) / 1e3,
                   truth_fugitive_t=mass_in(fug) / 1e3)
    else:
        obs, k, m = observe_snapshot(ev, rng, d["every"])
        r = estimate_snapshot(obs, k, m, seed=rep, duration_model=d["duration_model"], n_outer=mc,
                              rate_pod=d.get("rate_pod", False))
        out = _row(truth, r, scenario=scenario, design=design, rep=rep, n_obs=int(k),
                   measured_t=r.get("pre", np.nan) / 1e3, ue1_t=0.0, ue2_t=r.get("ue", np.nan) / 1e3,
                   truth_mon_t=np.nan, truth_unmon_t=np.nan, truth_fugitive_t=np.nan)
    out["seconds"] = time.time() - t0
    return out


# ------------------------------------------------------------------ summaries
def wilson(k, n, z=1.96):
    if n == 0:
        return np.nan, np.nan
    p = k / n; d = 1 + z * z / n; c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return max(0.0, c - h), min(1.0, c + h)


def summarize(df, by):
    rows = []
    for key, g in df.groupby(by):
        key = key if isinstance(key, tuple) else (key,)
        n = len(g); e = g.rel_err.to_numpy(); eb = g.rel_err_baseline.to_numpy()
        k = int(g.covered.sum()); lo, hi = wilson(k, n)
        se = e.std(ddof=1) / math.sqrt(n) if n > 1 else np.nan
        rows.append({**dict(zip(by, key)), "n": n, "truth_t_median": g.truth_t.median(),
                     "bias_pct": 100 * e.mean(), "bias_ci_lo_pct": 100 * (e.mean() - 1.96 * se),
                     "bias_ci_hi_pct": 100 * (e.mean() + 1.96 * se),
                     "bias_of_mean_pct": 100 * ((g.est_mean_t - g.truth_t) / g.truth_t).mean() if "est_mean_t" in g else np.nan,
                     "median_rel_err_pct": 100 * np.median(e), "mae_pct": 100 * np.abs(e).mean(),
                     "rmse_pct": 100 * math.sqrt(np.mean(e ** 2)),
                     "coverage_95": k / n, "coverage_ci_lo": lo, "coverage_ci_hi": hi,
                     "truth_below_interval": g.truth_below.mean(), "truth_above_interval": g.truth_above.mean(),
                     "rel_width_median": g.rel_width.median(),
                     "baseline_bias_pct": 100 * eb.mean(), "baseline_mae_pct": 100 * np.abs(eb).mean(),
                     "beats_baseline_frac": float((np.abs(e) < np.abs(eb)).mean()),
                     "replicates_without_detection": int((g.n_obs == 0).sum()),
                     "seconds_per_replicate": g.seconds.mean() if "seconds" in g else np.nan})
    return pd.DataFrame(rows)


def components(df):
    c = df[df.design.str.startswith("cms")].groupby(["scenario", "design"]).agg(
        n=("rep", "size"), truth_mon_t=("truth_mon_t", "mean"), measured_t=("measured_t", "mean"),
        ue1_t=("ue1_t", "mean"), ue1a_t=("ue1a_t", "mean"), ue1b_t=("ue1b_t", "mean"),
        truth_unmon_t=("truth_unmon_t", "mean"), ue2_t=("ue2_t", "mean"), ue2_undetected_t=("ue2_undetected_t", "mean"),
        truth_fugitive_t=("truth_fugitive_t", "mean")).reset_index()
    c["missed_in_monitored_t"] = c.truth_mon_t - c.measured_t          # what Type 1 should recover (+ measurement error)
    c["monitored_error_t"] = c.measured_t + c.ue1_t - c.truth_mon_t
    c["unmonitored_error_t"] = c.ue2_t - c.truth_unmon_t
    return c


def _log(tag, r):
    print(f"{tag:55s} truth {r['truth_t']:8.1f} t  est {r['est_t']:8.1f} [{r['lo_t']:.0f}, {r['hi_t']:.0f}]  "
          f"base {r['baseline_t']:8.1f}  {r.get('seconds', 0):.1f}s", flush=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--reps", type=int, default=200); ap.add_argument("--sweep-reps", type=int, default=100)
    ap.add_argument("--mc", type=int, default=1000)
    ap.add_argument("--out", default=os.path.join(HERE, "validation_outputs")); ap.add_argument("--quick", action="store_true")
    ap.add_argument("--only", default="all", choices=["all", "grid", "misspec", "coverage", "summarize"])
    ap.add_argument("--designs", default="", help="comma-separated subset of DESIGNS for the grid; their rows replace "
                    "those designs in an existing annual_truth_replicates.csv and all other rows are kept")
    a = ap.parse_args(); os.makedirs(a.out, exist_ok=True)
    reps = 3 if a.quick else a.reps; sreps = 3 if a.quick else a.sweep_reps; mc = 200 if a.quick else a.mc
    T0 = time.time(); P = lambda f: os.path.join(a.out, f)

    # 1. main grid (same truth for every design within a scenario and replicate)
    if a.only in ("all", "grid"):
        rows = []
        only = [d for d in a.designs.split(",") if d] or list(DESIGNS)
        keep = pd.DataFrame()
        if a.designs and os.path.exists(P("annual_truth_replicates.csv")):
            keep = pd.read_csv(P("annual_truth_replicates.csv")); keep = keep[~keep.design.isin(only)]
        for sc in SCENARIOS:
            for ds in only:
                for rep in range(reps):
                    r = run_replicate(sc, ds, rep, mc=mc); rows.append(r); _log(f"{sc} {ds} rep {rep}", r)
                pd.concat([keep, pd.DataFrame(rows)], ignore_index=True).to_csv(P("annual_truth_replicates.csv"),
                                                                               index=False)   # checkpoint
    # 2. misspecification of the Type 1 inputs (recommended configuration)
    if a.only in ("all", "misspec"):
        rows = []
        for name, kw in MISSPEC.items():
            for sc in ("renewal", "intermittent"):
                for dsn, (ms, me) in (("cms_full", (0.0, YEAR_H)), ("cms_campaign", (0.0, MON_END_CAMPAIGN))):
                    for rep in range(sreps):
                        rng = np.random.default_rng(1000 * list(SCENARIOS).index(sc) + rep)
                        ev = make_truth(sc, rng); truth = mass_in(ev)
                        obs = observe_cms(ev, rng, ms, me); r = estimate_cms(obs, ms, me, seed=rep, mc=mc, **kw)
                        row = _row(truth, r, model=name, scenario=sc, design=dsn, rep=rep, n_obs=len(obs),
                                   ue1_t=r["ue1"] / 1e3, ue2_t=r["ue2"] / 1e3, measured_t=r["measured"] / 1e3)
                        rows.append(row)
                    print(f"misspec '{name}' {sc} {dsn} done", flush=True)
            pd.DataFrame(rows).to_csv(P("misspec_sweep_replicates.csv"), index=False)
    # 3. coverage sweep: CMS monitored for 1..12 months, rest extrapolated (recommended configuration)
    if a.only in ("all", "coverage"):
        rows = []
        for months in ([2, 6, 12] if a.quick else [1, 2, 3, 4, 6, 8, 10, 12]):
            me = HOURS(Y0, Y0 + pd.DateOffset(months=months))
            for sc in ("renewal", "intermittent", "persistent"):
                for rep in range(sreps):
                    rng = np.random.default_rng(5000 + rep); ev = make_truth(sc, rng); truth = mass_in(ev)
                    obs = observe_cms(ev, rng, 0.0, me); r = estimate_cms(obs, 0.0, me, seed=rep, mc=mc, **REC)
                    rows.append(_row(truth, r, months=months, scenario=sc, rep=rep, n_obs=len(obs),
                                     ue2_t=r["ue2"] / 1e3))
            print(f"coverage sweep: {months} months done", flush=True)
            pd.DataFrame(rows).to_csv(P("coverage_sweep_replicates.csv"), index=False)

    # 4. summaries and figures from whatever replicate files exist
    df = pd.read_csv(P("annual_truth_replicates.csv"))
    summ = summarize(df, ["scenario", "design"]); summ.to_csv(P("annual_truth_summary.csv"), index=False)
    fly = df[df.design.str.startswith("fly") & (df.n_obs >= 3)]
    if len(fly):
        summarize(fly, ["scenario", "design"]).to_csv(P("annual_truth_summary_snapshot_k3.csv"), index=False)
    comp = components(df); comp.to_csv(P("annual_truth_components.csv"), index=False)
    print(summ.round(3).to_string(index=False)); print(comp.round(1).to_string(index=False))
    if os.path.exists(P("misspec_sweep_replicates.csv")):
        dm = pd.read_csv(P("misspec_sweep_replicates.csv"))
        dms = summarize(dm, ["scenario", "design", "model"])
        dms = dms.merge(dm.groupby(["scenario", "design", "model"]).ue1_t.mean().rename("ue1_t_mean").reset_index())
        dms.to_csv(P("misspec_sweep.csv"), index=False); print(dms.round(3).to_string(index=False))
    if os.path.exists(P("coverage_sweep_replicates.csv")):
        cov = pd.read_csv(P("coverage_sweep_replicates.csv"))
        covs = summarize(cov, ["scenario", "months"]); covs.to_csv(P("coverage_sweep.csv"), index=False)
        print(covs.round(3).to_string(index=False))

    import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt
    scen = list(SCENARIOS); x = np.arange(len(scen))
    fig, axes = plt.subplots(2, 2, figsize=(14, 8.5))
    for row, prefix in enumerate(("cms", "fly")):
        dss = [d for d in DESIGNS if d.startswith(prefix)]; w = 0.8 / len(dss)
        for j, ds in enumerate(dss):
            s = summ[summ.design == ds].set_index("scenario").reindex(scen)
            off = x + (j - (len(dss) - 1) / 2) * w
            axes[row, 0].bar(off, s.bias_pct, w, label=ds,
                             yerr=[s.bias_pct - s.bias_ci_lo_pct, s.bias_ci_hi_pct - s.bias_pct], capsize=2)
            axes[row, 1].bar(off, s.coverage_95, w, label=ds,
                             yerr=[s.coverage_95 - s.coverage_ci_lo, s.coverage_ci_hi - s.coverage_95], capsize=2)
        axes[row, 0].set_ylabel("bias of annual estimate (%)"); axes[row, 0].axhline(0, color="k", lw=0.5)
        axes[row, 1].set_ylabel("empirical coverage of 95 % interval"); axes[row, 1].axhline(0.95, color="r", ls="--", lw=0.8)
        axes[row, 1].set_ylim(0, 1.05); axes[row, 0].legend(fontsize=7)
        for ax in axes[row]:
            ax.set_xticks(x); ax.set_xticklabels(scen, rotation=15)
    axes[0, 0].set_title("CMS designs (error bars: 95 % CI of the mean)", fontsize=10)
    axes[0, 1].set_title("CMS designs (error bars: Wilson 95 % interval)", fontsize=10)
    axes[1, 0].set_title("Snapshot designs", fontsize=10); axes[1, 1].set_title("Snapshot designs", fontsize=10)
    fig.tight_layout(); fig.savefig(P("annual_truth_validation.png"), dpi=150); plt.close(fig)
    if os.path.exists(P("coverage_sweep.csv")):
        fig, axes = plt.subplots(1, 3, figsize=(13, 4))
        for sc, g in covs.groupby("scenario"):
            axes[0].plot(g.months, g.bias_pct, "o-", label=sc); axes[1].plot(g.months, g.rel_width_median, "o-", label=sc)
            axes[2].errorbar(g.months, g.coverage_95, yerr=[g.coverage_95 - g.coverage_ci_lo, g.coverage_ci_hi - g.coverage_95],
                             fmt="o-", capsize=2, label=sc)
        axes[0].set_ylabel("bias (%)"); axes[1].set_ylabel("median relative width of 95 % interval"); axes[2].set_ylabel("coverage")
        axes[2].axhline(0.95, color="r", ls="--", lw=0.8)
        for ax in axes:
            ax.set_xlabel("months monitored by CMS (rest extrapolated)"); ax.legend(fontsize=8)
        fig.tight_layout(); fig.savefig(P("coverage_sweep.png"), dpi=150); plt.close(fig)

    if a.only != "summarize":
        meta = dict(eameet=__version__, reps=reps, sweep_reps=sreps, mc=mc, only=a.only,
                    total_minutes=(time.time() - T0) / 60, machine=f"{platform.machine()}, {os.cpu_count()} cores",
                    python=platform.python_version(), numpy=np.__version__, pandas=pd.__version__)
        json.dump(meta, open(P(f"run_metadata_{a.only}.json"), "w"), indent=1); print(meta)


if __name__ == "__main__":
    main()
