"""
Site-level annualization pipelines of EAMEET v1.0 as single functions (used by the synthetic-truth
validation harness `validate_annual_truth.py` and by the Case Study 2 coverage sweep).

annualize_cms()      -- the Case Study 2 pipeline: measured REs/PREs (Eqs. 3, 6, 10, 11), Type 1
                        below-detection simulation over the monitored period (simulate_below_mdl),
                        Type 2 alternating-renewal extrapolation over the unmonitored period
                        (extrapolation), totals and 95 % interval by quadrature (Eqs. 12, 13).
annualize_snapshot() -- the Case Study 1 pipeline for snapshot (flyover / satellite) records: PREs
                        bounded by null detections (optionally re-simulated with the detection-conditioned
                        duration model of Section S3), event occupancy from the detection record
                        (Section S9) and a joint Monte Carlo ensemble of PRE + renewal UE draws.
Both return a dict with the component medians, the 95 % interval of the total and run metadata.
"""
import os
import sys
import time
import numpy as np
import pandas as pd
from scipy.stats import weibull_min

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from simulations import (simulate_below_mdl, extrapolation, sample_conditional_duration, null_repair_rate,
                         simulate_renewal_emissions, simulate_renewal_emissions_by_class,
                         calculate_total_simulation_time_steps)
from utils import fitting_distribution, probability_of_detection
from occupancy import occupancy_posterior

HOURS = lambda a, b: (pd.Timestamp(b) - pd.Timestamp(a)).total_seconds() / 3600.0


def _rss(a):
    return float(np.sqrt(np.sum(np.asarray(a, float) ** 2)))


def _fit_or_empirical(values, fit="weibull", min_n=5):
    v = np.asarray(values, float); v = v[np.isfinite(v) & (v > 0)]
    if len(v) >= min_n and fit is not None:
        return {"type": fit, "params": fitting_distribution(v, fit), "min": 0}
    return None


def site_level_episodes(events, window_start=None, window_end=None):
    """
    Aggregate concurrent events into site-level episodes for a SINGLE site-level renewal process
    (reviewer round 2, minor comment 1).

    The alternating renewal process of Section S4.2 allows one emission at a time. When events of different
    sources overlap, a site-level process must see their union: overlapping intervals are merged into one
    episode whose duration is the length of the union and whose quantity is the sum of the quantities of its
    events inside the window, so the episode rate is quantity / duration (the time-averaged site rate) and the
    measured mass is preserved. The site occupancy is then sum(episode durations) / monitored hours, i.e.
    the union of event hours, not their sum. Class-stratified simulation does not need this step when the
    events of each class do not overlap (one renewal process per class; concurrency between classes is
    represented by running the classes in parallel).

    events: DataFrame with startTime, endTime, rate (kg/h). Returns DataFrame(startTime, endTime, duration,
    quantity, rate, n_events).
    """
    ev = events.copy()
    st = pd.to_datetime(ev["startTime"]); en = pd.to_datetime(ev["endTime"])
    if window_start is not None:
        st = st.clip(lower=pd.Timestamp(window_start))
    if window_end is not None:
        en = en.clip(upper=pd.Timestamp(window_end))
    h = ((en - st).dt.total_seconds() / 3600.0).clip(lower=0.0)
    q = ev["rate"].astype(float).to_numpy() * h.to_numpy()
    order = np.argsort(st.to_numpy())
    rows, cur = [], None
    for i in order:
        if h.iloc[i] <= 0:
            continue
        a, b = st.iloc[i], en.iloc[i]
        if cur is None or a > cur[1]:
            if cur is not None:
                rows.append(cur)
            cur = [a, b, q[i], 1]
        else:
            cur[1] = max(cur[1], b); cur[2] += q[i]; cur[3] += 1
    if cur is not None:
        rows.append(cur)
    out = pd.DataFrame(rows, columns=["startTime", "endTime", "quantity", "n_events"])
    out["duration"] = (out.endTime - out.startTime).dt.total_seconds() / 3600.0
    out["rate"] = out.quantity / out.duration
    return out[["startTime", "endTime", "duration", "quantity", "rate", "n_events"]]


def rel_unc_to_sigma(u, convention="sd"):
    """Log-SD of a mean-preserving lognormal error from a relative quantification uncertainty u.
    convention="sd": u is the relative standard deviation (coefficient of variation), sigma^2 = ln(1 + u^2).
    convention="halfwidth95": u is the relative half-width of a 95 % interval, i.e. the relative SD is u / 1.96."""
    u = np.asarray(u, float)
    if convention == "halfwidth95":
        u = u / 1.96
    elif convention != "sd":
        raise ValueError("convention must be 'sd' or 'halfwidth95'")
    return np.sqrt(np.log1p(u ** 2))


def cms_joint_ensemble(rate, duration, rel_u, is_re, cms_dur_mask, classes, mon_h, unmon_h, n_iter=10_000, seed=0,
                       ue1a_draws=None, pod_fn=None, mdl=None, pod_correction=True, type2="by_class",
                       dur_sigma=np.log(2.0) / 1.96, dur_samples=None, shared_group=None, rho=0.0,
                       bootstrap=True, convention="sd", fit="weibull", carry_undetected=True, ht_mask=None,
                       measured_groups=None, class_mon_h=None, class_unmon_h=None, type1_mon_h=None,
                       type1_unmon_h=None):
    """
    Joint Monte Carlo ensemble of a CMS-monitored site (round-2 reviewer main comment 2): every iteration draws
    the measurement errors of every event, re-derives the unresolved-event (UE) terms FROM THOSE PERTURBED EVENTS,
    and sums the terms; the central estimate and the 95 % interval are percentiles of the ensemble of totals
    (no sum of component medians, no quadrature).

    Per iteration i:
      * rates: mean-preserving lognormal factor with log-SD sigma_j = rel_unc_to_sigma(rel_u_j, convention);
        within `shared_group` (labels; e.g. all CMS events) the standard-normal deviates are mixed as
        sqrt(rho) z_group + sqrt(1 - rho) z_j, so rho = 1 is a fully shared (systematic) CMS calibration error.
        For REs (quantity records) the factor is applied to the quantity.
      * durations: CMS-derived PREs (cms_dur_mask) get a mean-preserving lognormal factor with log-SD dur_sigma
        (ln 2 / 1.96: 95 % of factors within 0.5-2x); events with a sample in `dur_samples` {index: array of
        durations} draw their duration from it (detection-conditioned flyover PRE); REs keep their duration.
      * measured term = sum of perturbed rate x duration.
      * Type 1a = ue1a_draws[i] (inventory simulation; independent of the measured events, paired by index).
      * Type 1b = Horvitz-Thompson: each perturbed CMS-derived PRE with rate >= MDL stands for NB(1, POD(q)) missed
        events of the same mass (ht_mask: events detected by the CMS; default all non-RE events).
      * Type 2: events are resampled with replacement within each class (parameter uncertainty of the occupancy
        and of the rate-duration sample), the class occupancy is the resampled duration sum / monitored hours, and
        one alternating renewal process per class (paired rate-duration draws) runs over the unmonitored hours.
        type2="pooled" reproduces v1.0 (one process, Weibull marginals refit to the resample, independent draws).
      * the Type 1 rate per monitored hour is carried into the unmonitored hours (carry_undetected).
    measured_groups: optional labels (one per event); the measured term is also returned per group
           (out["measured_by"][label], per-iteration arrays) for component figures.
    classes: array of class labels, one per event (None: the event is measured but not extrapolated). Returns
    dict of per-iteration arrays and summaries.
    class_mon_h, class_unmon_h: optional dicts {class label: hours} (v1.0.4, reviewer round 3, comment 2) giving the
           monitored and unmonitored hours of individual classes when the technologies that observe them do not
           cover the same period (e.g. a CMS whose record ends before the last flyover survey). Classes without an
           entry use mon_h and unmon_h. by_class Type 2 only.
    type1_mon_h, type1_unmon_h: optional hours over which the Type 1 draws were simulated and into which the Type 1
           rate per monitored hour is carried (default mon_h, unmon_h).
    """
    rng = np.random.default_rng(seed)
    rate = np.asarray(rate, float); duration = np.asarray(duration, float); n = rate.size
    is_re = np.asarray(is_re, bool); cms_dur_mask = np.asarray(cms_dur_mask, bool)
    sig = rel_unc_to_sigma(np.asarray(rel_u, float), convention)
    classes = np.asarray(classes)
    labels = list(dict.fromkeys(classes.tolist()))
    cls_idx = [np.flatnonzero(classes == c) for c in labels if c is not None]   # label None: not extrapolated
    grp = None if shared_group is None else np.asarray(shared_group)
    grp_ids = None if grp is None else {g: np.flatnonzero(grp == g) for g in dict.fromkeys(grp.tolist()) if g is not None}
    dur_samples = dur_samples or {}
    nonre = ~is_re if ht_mask is None else np.asarray(ht_mask, bool)
    class_mon_h = class_mon_h or {}; class_unmon_h = class_unmon_h or {}
    cls_lab = [c for c in labels if c is not None]
    cls_mon = [float(class_mon_h.get(c, mon_h)) for c in cls_lab]
    cls_unmon = [float(class_unmon_h.get(c, unmon_h)) for c in cls_lab]
    if (class_mon_h or class_unmon_h) and type2 != "by_class":
        raise ValueError("class_mon_h / class_unmon_h require type2='by_class'")
    t1_mon = mon_h if type1_mon_h is None else float(type1_mon_h)
    t1_unmon = unmon_h if type1_unmon_h is None else float(type1_unmon_h)
    f_ue = t1_unmon / t1_mon if t1_mon > 0 else 0.0
    out = {k: np.zeros(n_iter) for k in ("measured", "ue1a", "ue1b", "ue2_detected", "ue2_undetected", "total")}
    mg = None if measured_groups is None else np.asarray(measured_groups)
    mg_idx = {} if mg is None else {g: np.flatnonzero(mg == g) for g in dict.fromkeys(mg.tolist())}
    out["measured_by"] = {g: np.zeros(n_iter) for g in mg_idx}
    for it in range(n_iter):
        z = rng.standard_normal(n)
        if grp_ids and rho > 0:
            for g, ix in grp_ids.items():
                z[ix] = np.sqrt(rho) * rng.standard_normal() + np.sqrt(1.0 - rho) * z[ix]
        q = rate * np.exp(sig * z - 0.5 * sig ** 2)
        d = duration.copy()
        if cms_dur_mask.any():
            zd = rng.standard_normal(int(cms_dur_mask.sum()))
            d[cms_dur_mask] = duration[cms_dur_mask] * np.exp(dur_sigma * zd - 0.5 * dur_sigma ** 2)
        for j, s in dur_samples.items():
            d[j] = float(s[rng.integers(len(s))])
        m = q * d
        meas = float(m.sum())
        for g, ix in mg_idx.items():
            out["measured_by"][g][it] = float(m[ix].sum())
        u1a = float(ue1a_draws[it % len(ue1a_draws)]) if ue1a_draws is not None and len(ue1a_draws) else 0.0
        u1b = 0.0
        if pod_correction and pod_fn is not None and nonre.any():
            keep = nonre & (q >= float(mdl))
            if keep.any():
                p = np.clip(np.asarray(pod_fn(q[keep]) if callable(pod_fn) else np.full(keep.sum(), pod_fn), float), 1e-3, 1.0)
                u1b = float((rng.negative_binomial(1, p) * m[keep]).sum())
        u2 = 0.0
        if unmon_h > 0 and n > 0:
            if type2 == "by_class":
                for ix, c_mon, c_unmon in zip(cls_idx, cls_mon, cls_unmon):
                    b = rng.choice(ix, size=ix.size, replace=True) if bootstrap else ix
                    occ = min(1.0, float(d[b].sum()) / c_mon)
                    if c_unmon > 0:
                        u2 += simulate_renewal_emissions(c_unmon, occ, q[b], d[b], rng, paired=True)[0]
            else:
                pool_ix = np.concatenate(cls_idx) if cls_idx else np.arange(n)
                b = rng.choice(pool_ix, size=pool_ix.size, replace=True) if bootstrap else pool_ix
                occ = min(1.0, float(d[b].sum()) / mon_h)
                if fit is not None and b.size >= 5:
                    rp = weibull_min.fit(q[b], floc=0); dp = weibull_min.fit(d[b], floc=0)
                    rs = weibull_min.rvs(*rp, size=512, random_state=rng); ds = weibull_min.rvs(*dp, size=512, random_state=rng)
                    u2 = simulate_renewal_emissions(unmon_h, occ, rs, ds, rng, mean_duration=weibull_min.mean(*dp))[0]
                else:
                    u2 = simulate_renewal_emissions(unmon_h, occ, q[b], d[b], rng)[0]
        u2u = (u1a + u1b) * f_ue if carry_undetected else 0.0
        out["measured"][it], out["ue1a"][it], out["ue1b"][it] = meas, u1a, u1b
        out["ue2_detected"][it], out["ue2_undetected"][it] = u2, u2u
        out["total"][it] = meas + u1a + u1b + u2 + u2u
    out["ue1"] = out["ue1a"] + out["ue1b"]; out["ue2"] = out["ue2_detected"] + out["ue2_undetected"]
    summ = {}
    for k in ("measured", "ue1a", "ue1b", "ue1", "ue2_detected", "ue2_undetected", "ue2", "total"):
        a = out[k]
        summ[k] = dict(median=float(np.median(a)), mean=float(np.mean(a)), lo=float(np.percentile(a, 2.5)),
                       hi=float(np.percentile(a, 97.5)))
    out["summary"] = summ
    return out


def annualize_cms(events, monitored_start, monitored_end, year_start, year_end,
                  technology="Qube", mdl_define=None, pod_define=None, pod_model="mdl_gated", coverage=None,
                  rel_q=0.40, cms_dur_mult=(0.5, 2.0), mc_type1=1000, mc_type2=1000, fit="weibull",
                  seed=99, leak_data=None, type2="by_class", num_components=None,
                  n_inventory=None, leak_frequency=None, pod_correction=True, interval="joint",
                  convention="halfwidth95", rho_cms=0.0, bootstrap=True):
    """
    Case Study 2 pipeline for a site observed by a continuous monitoring system (and operational records).

    events: DataFrame from convert_to_emission_event_model (columns rate, duration, quantity, startTime,
            endTime, sourceLocation, event_type optional). All PREs are treated as CMS-derived (duration
            multiplier `cms_dur_mult`); REs carry quantification uncertainty only.
    type2: "by_class" (default since v1.0.3): one renewal process per source feature (sourceLocation) with its
           own occupancy and its own observed (rate, duration) pairs (Section S4.2, class-stratified), summed
           over classes; "pooled" (v1.0): one renewal process for the site with pooled fitted marginals.
    pod_model: "mdl_gated" (default since v1.0.3; the Type 1 POD rises from 0 below the MDL to the plateau
           above it) or "flat" (v1.0: a constant POD regardless of rate, so the MDL does not enter).
    n_inventory, leak_frequency: site component inventory and leaking fraction for the Type 1 term (see
           simulations.simulate_below_mdl); without them the v1.0 generic prior is used with a warning.
    pod_correction: (default since v1.0.3) the Type 1 term has two parts. Type 1a: the inventory-based
           simulation of small undetected sources over the gap hours (simulate_below_mdl). Type 1b: a
           Horvitz-Thompson correction for detectable events the CMS missed (POD < 1 above the MDL): each detected
           CMS-derived PRE with rate q >= MDL stands for 1/POD(q) events, so the number of missed events like it
           is negative-binomial NB(1, POD(q)) with mean (1 - POD)/POD and the missed mass is sum q*d*M. The Type 1
           rate per monitored hour (1a + 1b) is also carried into the unmonitored hours (`ue2_undetected`),
           because undetected sources keep emitting after monitoring stops; the Type 2 renewal process replays
           detected event classes only. pod_correction=False reproduces v1.0.
    interval: "joint" (default since v1.0.3): one joint Monte Carlo ensemble (cms_joint_ensemble) with mc_type2
           iterations in which the measurement errors of every event are drawn, the Type 1b and Type 2 terms are
           re-derived from the perturbed events (dependence between measured emissions and the UEs they
           parameterize), events are resampled within each class (parameter uncertainty) and the terms are
           summed per iteration; total = ensemble median, interval = 2.5/97.5 percentiles of the totals.
           "quadrature": v1.0 (sum of component medians, percentile deviations combined in quadrature, Eqs. 10-13).
    convention: rel_q is the half-width of a 95 % interval ("halfwidth95", default; the way technology vendors
           usually report quantification uncertainty) or a relative standard deviation ("sd"). Vendors differ:
           set it to match the reporting convention of the technology.
    rho_cms: correlation of the CMS rate errors across events (0 independent, 1 fully shared calibration error).
    Returns dict(measured, measured_lo, measured_hi, ue1, ue1_lo, ue1_hi, ue1a, ue1b, ue2, ue2_lo, ue2_hi,
                 ue2_detected, ue2_undetected, total, total_lo, total_hi, phi, budget_h, seconds); with
                 interval="joint" also total_mean and `draws` (per-iteration arrays).
    """
    t0 = time.time()
    ev = events.copy()
    if len(ev) == 0:
        ev = pd.DataFrame(columns=["rate", "duration", "quantity", "startTime", "endTime", "sourceLocation"])
    ev["quantity"] = ev["rate"].astype(float) * ev["duration"].astype(float)
    is_re = ev["event_type"].eq("RE").to_numpy() if "event_type" in ev.columns else np.zeros(len(ev), bool)
    m_lo, m_hi = cms_dur_mult
    pt = ev["quantity"].to_numpy(float)
    up = np.where(is_re, pt * rel_q, pt * np.sqrt(rel_q ** 2 + (m_hi - 1.0) ** 2))
    dn = np.where(is_re, pt * rel_q, pt * np.sqrt(rel_q ** 2 + (1.0 - m_lo) ** 2))
    measured, meas_up, meas_dn = float(pt.sum()), _rss(up), _rss(dn)

    # Type 1: undetected emissions during the monitored period (gap hours of the coverage schedule)
    e1 = ev.copy()
    e1["source"] = "site"
    e1["start_time"] = pd.to_datetime(e1["startTime"], format="ISO8601").dt.strftime("%Y-%m-%d %H:%M:%S") if len(e1) else []
    e1["end_time"] = pd.to_datetime(e1["endTime"], format="ISO8601").dt.strftime("%Y-%m-%d %H:%M:%S") if len(e1) else []
    tech_name = "define_technology" if technology in ("define_technology", "User Defined") else technology
    cov = None if coverage is None else {tech_name: coverage}
    budget_h = calculate_total_simulation_time_steps(e1, pd.Timestamp(monitored_start), pd.Timestamp(monitored_end),
                                                     coverage=coverage) if len(e1) else HOURS(monitored_start, monitored_end)
    if n_inventory is not None:
        budget_h = HOURS(monitored_start, monitored_end)
    np.random.seed(seed)
    if len(e1) and budget_h > 0:
        res = simulate_below_mdl(e1, pd.Timestamp(monitored_start), pd.Timestamp(monitored_end),
                                 mc_iterations=mc_type1, technologies=[tech_name], mdl_define=mdl_define,
                                 pod_define=pod_define, pod_model=pod_model, consider_wind=False, coverage=cov,
                                 leak_data=leak_data, num_components=num_components,
                                 n_inventory=n_inventory, leak_frequency=leak_frequency,
                                 # inventory fugitives are separate components that keep leaking while other
                                 # equipment alarms (Type 3 UEs), so they are simulated over every monitored hour
                                 exclude_observed_events=n_inventory is None, return_draws=True)
        ue1, ue1_lo, ue1_hi = float(res[6]), float(res[7]), float(res[8])
        ue1a_draws = np.asarray(res[9], float)
    else:
        ue1 = ue1_lo = ue1_hi = 0.0
        ue1a_draws = np.zeros(1)
    ue1a, ue1a_lo, ue1a_hi = ue1, ue1_lo, ue1_hi

    if interval == "joint":
        mon_h = HOURS(monitored_start, monitored_end)
        unmon_h = max(HOURS(monitored_end, year_end), 0.0) + max(HOURS(year_start, monitored_start), 0.0)
        pod_fn, mdl = probability_of_detection(technology="User Defined" if tech_name == "define_technology" else technology,
                                               mdl_define=mdl_define, pod_define=pod_define, pod_model=pod_model)
        cls = ev["sourceLocation"].astype(str).to_numpy() if type2 == "by_class" else np.full(len(ev), "site")
        J = cms_joint_ensemble(ev["rate"].to_numpy(float), ev["duration"].to_numpy(float), np.full(len(ev), rel_q),
                               is_re, ~is_re, cls, mon_h, unmon_h, n_iter=mc_type2, seed=seed, ue1a_draws=ue1a_draws,
                               pod_fn=pod_fn, mdl=mdl, pod_correction=pod_correction, type2=type2,
                               dur_sigma=np.log(m_hi) / 1.96, shared_group=np.where(is_re, None, "CMS"), rho=rho_cms,
                               bootstrap=bootstrap, convention=convention, fit=fit, carry_undetected=pod_correction)
        S = J["summary"]; g = lambda k, f: S[k][f]
        phi = min(1.0, float(ev["duration"].astype(float).sum()) / mon_h) if mon_h > 0 else 0.0
        return dict(measured=g("measured", "median"), measured_lo=g("measured", "lo"), measured_hi=g("measured", "hi"),
                    ue1=g("ue1", "median"), ue1_lo=g("ue1", "lo"), ue1_hi=g("ue1", "hi"),
                    ue1a=g("ue1a", "median"), ue1b=g("ue1b", "median"),
                    ue2=g("ue2", "median"), ue2_lo=g("ue2", "lo"), ue2_hi=g("ue2", "hi"),
                    ue2_detected=g("ue2_detected", "median"), ue2_undetected=g("ue2_undetected", "median"),
                    total=g("total", "median"), total_lo=g("total", "lo"), total_hi=g("total", "hi"),
                    total_mean=g("total", "mean"), phi=phi, budget_h=float(budget_h), n_events=int(len(ev)),
                    seconds=time.time() - t0, draws={k: J[k] for k in ("measured", "ue1", "ue2", "total")})

    # Type 1b: Horvitz-Thompson correction for detectable CMS events that were missed (POD < 1 above the MDL)
    ue1b = ue1b_lo = ue1b_hi = 0.0
    hours_mon = HOURS(monitored_start, monitored_end)
    if pod_correction and len(ev) and np.any(~is_re):
        pod_fn, mdl = probability_of_detection(technology="User Defined" if tech_name == "define_technology" else technology,
                                               mdl_define=mdl_define, pod_define=pod_define, pod_model=pod_model)
        q_pre, m_pre = ev["rate"].to_numpy(float)[~is_re], pt[~is_re]
        keep = q_pre >= float(mdl)
        if keep.any():
            p = np.asarray(pod_fn(q_pre[keep]) if callable(pod_fn) else np.full(keep.sum(), pod_fn), float)
            p = np.clip(p, 1e-3, 1.0)
            rng1b = np.random.default_rng(seed + 7)
            draws = (rng1b.negative_binomial(1, p, size=(mc_type1, p.size)) * m_pre[keep]).sum(axis=1)
            ue1b = float(np.sum(m_pre[keep] * (1 - p) / p))            # expectation
            ue1b_lo, ue1b_hi = float(np.percentile(draws, 2.5)), float(np.percentile(draws, 97.5))
        ue1 = ue1a + ue1b
        ue1_lo = ue1 - float(np.hypot(ue1a - ue1a_lo, ue1b - ue1b_lo))
        ue1_hi = ue1 + float(np.hypot(ue1a_hi - ue1a, ue1b_hi - ue1b))

    # Type 2: alternating renewal process over the unmonitored remainder of the year
    unmon_h = max(HOURS(monitored_end, year_end), 0.0) + max(HOURS(year_start, monitored_start), 0.0)
    mon_h = HOURS(monitored_start, monitored_end)
    rates = ev["rate"].to_numpy(float); durs = ev["duration"].to_numpy(float)
    phi = min(1.0, float(durs.sum()) / mon_h) if mon_h > 0 else 0.0
    if unmon_h > 0 and len(ev) > 0 and phi > 0 and type2 == "by_class":
        classes = []
        for src, g in ev.groupby("sourceLocation"):
            classes.append(dict(occupancy=min(1.0, float(g["duration"].sum()) / mon_h),
                                rate_array=g["rate"].to_numpy(float), duration_array=g["duration"].to_numpy(float), paired=True))
        rng = np.random.default_rng(seed)
        b = np.array([simulate_renewal_emissions_by_class(unmon_h, classes, rng)[0] for _ in range(mc_type2)])
        ue2, ue2_lo, ue2_hi = float(np.median(b)), float(np.percentile(b, 2.5)), float(np.percentile(b, 97.5))
    elif unmon_h > 0 and len(ev) > 0 and phi > 0:
        rate_fit, dur_fit = _fit_or_empirical(rates, fit), _fit_or_empirical(durs, fit)
        np.random.seed(seed)
        boot = extrapolation({"UNKNOWN": phi}, {"UNKNOWN": rates}, {"UNKNOWN": durs},
                             pd.Timestamp(year_start), pd.Timestamp(year_start) + pd.Timedelta(hours=unmon_h),
                             mc_type2, fitted_rate_dist=rate_fit, fitted_duration_dist=dur_fit)["UNKNOWN"]
        b = np.asarray(boot, float)
        ue2, ue2_lo, ue2_hi = float(np.median(b)), float(np.percentile(b, 2.5)), float(np.percentile(b, 97.5))
    else:
        ue2 = ue2_lo = ue2_hi = 0.0
    ue2_detected = ue2

    # undetected share carried into the unmonitored hours at the Type 1 rate per monitored hour
    ue2_undetected = 0.0
    if pod_correction and unmon_h > 0 and hours_mon > 0 and ue1 > 0:
        f = unmon_h / hours_mon
        ue2_undetected = ue1 * f
        ue2 = ue2_detected + ue2_undetected
        ue2_lo = ue2 - float(np.hypot(ue2_detected - ue2_lo, (ue1 - ue1_lo) * f))
        ue2_hi = ue2 + float(np.hypot(ue2_hi - ue2_detected, (ue1_hi - ue1) * f))

    total = measured + ue1 + ue2
    total_dn = float(np.sqrt(meas_dn ** 2 + (ue1 - ue1_lo) ** 2 + (ue2 - ue2_lo) ** 2))
    total_up = float(np.sqrt(meas_up ** 2 + (ue1_hi - ue1) ** 2 + (ue2_hi - ue2) ** 2))
    return dict(measured=measured, measured_lo=measured - meas_dn, measured_hi=measured + meas_up,
                ue1=ue1, ue1_lo=ue1_lo, ue1_hi=ue1_hi, ue1a=ue1a, ue1b=ue1b, ue2=ue2, ue2_lo=ue2_lo, ue2_hi=ue2_hi,
                ue2_detected=ue2_detected, ue2_undetected=ue2_undetected,
                total=total, total_lo=total - total_dn, total_hi=total + total_up,
                phi=phi, budget_h=float(budget_h), n_events=int(len(ev)), seconds=time.time() - t0)


def annualize_snapshot(events, obs, year_start, year_end, k, m, pod_survey=0.9, rel_q=0.25,
                       duration_model="bracket", n_outer=1000, fit="weibull", seed=0,
                       LPR=0.006, p_max=0.25, visit_interval_days=7.0, leaks_per_site=10.0,
                       prior=(1.0, 1.0), null_pod_fn=None):
    """
    Case Study 1 pipeline for snapshot surveys (flyover / satellite) of one site.

    events: output of convert_to_emission_event_model for the site's positive detections bracketed by its
            null detections (columns rate, duration, startTime, endTime, first_detection, last_detection,
            uncertainties optional).
    obs:    the observation table (columns rate, time) used for the null-detection chain of the
            detection-conditioned duration model (duration_model="conditional").
    k, m:   detection dates and observation dates of the site (occupancy model, Section S9).
    duration_model: "bracket" (previous version: PRE spans the null-detection bracket clipped to the year; biased
            upward in the synthetic-truth validation, Section S13) or "conditional" (Section S3: median
            detection-conditioned duration). Use "conditional" with `null_pod_fn` for the configuration of Case
            Study 1 (platform-aware soft null bounds; the Case Study 1 ensemble itself is
            case study/cs1_joint_ensemble.py, duration="conditional_soft"). The default "bracket" is kept only for
            backward compatibility.
    null_pod_fn: optional POD(q) of the survey technology at rate q; each null detection is then a valid bound with
            the POD at the event's rate (platform-aware soft bounds) instead of the flat `pod_survey`.
    Returns dict(pre, ue, total, total_lo, total_hi, phi_mean, n_events, seconds).
    """
    t0 = time.time()
    rng = np.random.default_rng(seed)
    y0, y1 = pd.Timestamp(year_start), pd.Timestamp(year_end)
    year_h = HOURS(y0, y1)
    ev = events.copy()
    rows = []
    nulls = obs[obs["rate"] == 0].copy() if obs is not None else pd.DataFrame(columns=["time"])
    nulls["time"] = pd.to_datetime(nulls["time"])
    q_max = float(ev["rate"].max()) if len(ev) else 1.0
    for i, (_, e) in enumerate(ev.iterrows()):
        st, en = pd.to_datetime(e["startTime"]), pd.to_datetime(e["endTime"])
        rate = float(e["rate"])
        if duration_model == "conditional":
            tf, tl = pd.to_datetime(e["first_detection"]), pd.to_datetime(e["last_detection"])
            before = nulls[nulls.time < tf].sort_values("time", ascending=False)
            after = nulls[nulls.time > tl].sort_values("time")
            p_null = float(null_pod_fn(rate)) if null_pod_fn is not None else pod_survey
            pnd_chain = [(t, p_null) for t in before.time]
            snd_chain = [(t, p_null) for t in after.time]
            t_pnd, pnd_pod = (pnd_chain[0][0], p_null) if pnd_chain else (y0, 1.0)
            t_snd, snd_pod = (snd_chain[0][0], p_null) if snd_chain else (y1, 1.0)
            nrr = null_repair_rate(LPR, rate, q_max, p_max=p_max, visit_interval_days=visit_interval_days,
                                   leaks_per_site=leaks_per_site)
            r = sample_conditional_duration(tf, tl, max(t_pnd, y0), min(t_snd, y1), LPR=LPR, NRR=nrr, N=20_000,
                                            seed=seed * 1000 + i, pnd_pod=pnd_pod, snd_pod=snd_pod,
                                            pnd_fallbacks=[(max(t, y0), p) for t, p in pnd_chain[1:]],
                                            snd_fallbacks=[(min(t, y1), p) for t, p in snd_chain[1:]],
                                            pnd_floor=y0, snd_ceiling=y1, nrr_interval_days=visit_interval_days)
            hours = r["sim_duration_h"]
        else:
            hours = max(HOURS(max(st, y0), min(en, y1)), 0.0)
        rows.append((rate, hours))
    pre_hours = float(sum(h for _, h in rows))
    pre_point = float(sum(r * h for r, h in rows))

    # occupancy posterior of the site from k detections in m attempts (flat prior for a single site)
    g, pdf, summ = occupancy_posterior(float(k), float(m), pod_survey, prior)
    cdf = np.concatenate([[0.0], np.cumsum(0.5 * (pdf[1:] + pdf[:-1]) * np.diff(g))]); cdf /= cdf[-1]
    rates = np.array([r for r, _ in rows], float); durs = np.array([h for _, h in rows], float)
    rate_fit, dur_fit = _fit_or_empirical(rates, fit), _fit_or_empirical(durs, fit)
    window_h = max(year_h - pre_hours, 0.0)

    pre_draws = np.empty(n_outer); ue_draws = np.empty(n_outer)
    for it in range(n_outer):
        pre_draws[it] = sum(r * (1 + rng.uniform(-rel_q, rel_q)) * h for r, h in rows)
        if window_h <= 0 or len(rows) == 0:
            ue_draws[it] = 0.0; continue
        idx = rng.integers(0, len(rows), size=len(rows))
        if rate_fit is not None and dur_fit is not None and len(rows) >= 5:
            rp = weibull_min.fit(rates[idx], floc=0); dp = weibull_min.fit(durs[idx], floc=0)
            rs = weibull_min.rvs(*rp, size=512, random_state=rng); ds = weibull_min.rvs(*dp, size=512, random_state=rng)
            mean_d = weibull_min.mean(*dp)
        else:
            rs, ds, mean_d = rates[idx], durs[idx], float(np.mean(durs[idx]))
        phi = float(np.interp(rng.random(), cdf, g))
        ue_draws[it] = simulate_renewal_emissions(window_h, phi, rs, ds, rng, mean_duration=mean_d)[0]
    tot = pre_draws + ue_draws
    return dict(pre=pre_point, pre_hours=pre_hours, ue=float(np.median(ue_draws)), total=float(np.median(tot)),
                total_lo=float(np.percentile(tot, 2.5)), total_hi=float(np.percentile(tot, 97.5)),
                phi_mean=float(summ["mean"]), n_events=int(len(ev)), seconds=time.time() - t0)
