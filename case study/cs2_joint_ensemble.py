"""
Case Study 2 (Site A) annual total from ONE joint Monte Carlo ensemble (reviewer round 2, main comment 2).

Replaces the sum of component medians with bounds combined in quadrature (former MS Eqs. 10-13, now SI Eqs. S8-S11). In every iteration the
measurement errors of every event are drawn, the unresolved-event (UE) terms are re-derived from the perturbed
events, and the terms are summed; the annual total and its 95 % interval are the median and the 2.5 / 97.5
percentiles of the ensemble of totals (EAMEET_v1/annualize.py: cms_joint_ensemble).

  measured   86 events (75 CMS-derived PREs, 1 flyover-only PRE, 10 operational REs). Rate errors: mean-preserving
             lognormal; the relative uncertainty assumed for each technology (CMS 40 %, operational 30 %, flyover
             25 % per pass, 14.5 % for the three-pass merged event) is the half-width of a 95 % interval, as vendors
             usually report it (convention "halfwidth95": SD = u / 1.96; variant: relative standard deviation). CMS durations: mean-preserving lognormal factor, 95 % of factors in 0.5-2x. Flyover PRE:
             duration drawn from its detection-conditioned sample (Section S3; same inputs as the notebook).
  Type 1a    below-MDL components from a site inventory (n_inventory, leak_frequency; simulate_below_mdl with the
             MDL-gated Qube POD over all monitored hours); draws paired with the other terms by iteration.
  Type 1b    Horvitz-Thompson correction for detectable CMS events missed by the CMS (POD < 1 above the MDL).
  Type 2     one alternating renewal process per event class (CMS PREs by equipment; operational REs; the facility
             flyover PRE), events resampled within class each iteration (parameter uncertainty), occupancy from the
             resampled durations; plus the Type 1 rate per monitored hour carried into August-December.
Dependence variants: shared CMS calibration error (rho 0 / 0.5 / 1), shared flyover error across its three passes,
uncertainty convention, CMS duration range, no resampling, class definitions, v1.0 configuration, the published
quadrature total. Round 3 (comments 2 and 4): P, the CMS record taken to end with its last alarm (30 April) instead
of being assumed to run to 31 July; Q, the Qube MDL read as the rate of 90 % of the POD plateau instead of 50 %. Monte Carlo convergence (1,000-20,000 iterations) is reported separately from calibration, which is
assessed by the synthetic-truth validation (SI Section S13).

Outputs: cs2_outputs/cs2_joint_ensemble.{csv,md}, cs2_outputs/cs2_joint_convergence.csv,
         cs2_outputs/cs2_joint_total.npy (headline ensemble of totals, kg), cs2_joint_headline_draws.npz (all terms)
"""
import os, sys, time, platform
import multiprocessing as mp
try:
    mp.set_start_method("fork", force=True)
except RuntimeError:
    pass
import warnings
import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "EAMEET_v1"))
from annualize import cms_joint_ensemble                                    # noqa: E402
from simulations import simulate_below_mdl, sample_conditional_duration, null_repair_rate   # noqa: E402
from utils import probability_of_detection                                  # noqa: E402

OUT = os.path.join(HERE, "cs2_outputs"); os.makedirs(OUT, exist_ok=True)
MON_START, MON_END = pd.Timestamp("2024-01-01 00:00:00"), pd.Timestamp("2024-07-31 23:59:59")
YEAR_END = pd.Timestamp("2024-12-31 23:59:59")
H = lambda a, b: (pd.Timestamp(b) - pd.Timestamp(a)).total_seconds() / 3600.0
MON_H, UNMON_H = H(MON_START, MON_END), H(MON_END, YEAR_END)
TECH = "Qube"
N_INV, LEAK_FREQ = 300, 0.02          # site component inventory and leaking fraction (assumption; see variants)
N_ITER, SEED, CHUNKS = 10_000, 2024, 12
CMS_END = pd.Timestamp("2024-04-30 23:59:59")   # variant P: the last CMS alarm ends on 30 April (Table S3)
MDL_Q90 = 0.2                          # variant Q: half-plateau rate if 2 kg/h is where the POD reaches 0.9 x plateau
FLY_PASS_U = 0.25                      # flyover relative uncertainty of one pass

EV = pd.read_csv(os.path.join(HERE, "emission_events_case_study_2.csv"))
RATE = EV["rate"].to_numpy(float); DUR = EV["duration"].to_numpy(float)
REL_U = (EV["uncertainties"] / EV["rate"]).to_numpy(float)
IS_RE = EV["event_type"].eq("RE").to_numpy()
CMS = EV["obs_kind"].eq("CMS").to_numpy()
FLY = EV["start_end_simulated"].astype(bool).to_numpy()
CLS_EQUIP = np.where(CMS, "CMS/" + EV["equipment_of_record"], np.where(IS_RE, "Operational", "Flyover"))
CLS_KIND = EV["obs_kind"].to_numpy()


def flyover_duration_samples(n=100_000, t_last=None, t_snd=MON_END, rate=None):
    """Detection-conditioned duration draws of the flyover-only PRE (inputs of Case_study_No2.ipynb).
    t_last / t_snd / rate override the last detection, the succeeding bound and the rate (truncated monitoring)."""
    e = EV[FLY].iloc[0]
    q_max = float(EV.loc[EV.event_type == "PRE", "rate"].max())
    rate = float(e["rate"]) if rate is None else float(rate)
    nrr = null_repair_rate(0.006, rate, q_max, p_max=0.25, visit_interval_days=7, leaks_per_site=10)
    chain = [(pd.Timestamp("2024-04-01 16:14"), 0.9), (pd.Timestamp("2024-01-07 17:31"), 0.9),
             (pd.Timestamp("2024-01-01 17:31"), 0.9)]                       # OGI-4, FLY-1, OGI-1 null detections
    r = sample_conditional_duration(pd.Timestamp(e["first_detection"]),
                                    pd.Timestamp(e["last_detection"]) if t_last is None else pd.Timestamp(t_last),
                                    chain[0][0], t_snd, LPR=0.006, NRR=nrr, N=n, seed=0, pnd_pod=0.9,
                                    pnd_fallbacks=chain[1:], pnd_floor=MON_START, nrr_interval_days=7)
    return np.asarray(r["dur_samples"], float), r


def type1a_draws(n_iter, n_inventory=N_INV, leak_frequency=LEAK_FREQ, legacy=False, seed=SEED, mon_end=MON_END,
                 mdl=None):
    """mon_end: end of the CMS record (variant P). mdl: half-plateau rate of the MDL-gated POD if not the library
    value (variant Q; user-defined technology with the same plateau of 0.9)."""
    tech, kw_t = ([TECH], {}) if mdl is None else (["define_technology"], dict(mdl_define=mdl, pod_define=0.9))
    e1 = EV.copy(); e1["source"] = "site"
    e1["start_time"] = pd.to_datetime(e1["startTime"], format="ISO8601").dt.strftime("%Y-%m-%d %H:%M:%S")
    e1["end_time"] = pd.to_datetime(e1["endTime"], format="ISO8601").dt.strftime("%Y-%m-%d %H:%M:%S")
    np.random.seed(seed)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        if legacy:   # v1.0: generic component prior, flat POD 0.9, gap hours only
            r = simulate_below_mdl(e1, MON_START, MON_END, mc_iterations=n_iter, technologies=[TECH], pod_model="flat",
                                   return_draws=True)
        else:
            r = simulate_below_mdl(e1, MON_START, mon_end, mc_iterations=n_iter, technologies=tech,
                                   pod_model="mdl_gated", n_inventory=n_inventory, leak_frequency=leak_frequency,
                                   exclude_observed_events=False, return_draws=True, **kw_t)
    return np.asarray(r[9], float)


_KW = {}   # configuration of the current run, inherited by the forked workers (the POD function is not picklable)


def _chunk(args):
    seed, n, s0 = args
    kw = dict(_KW)
    u = kw.pop("ue1a", None)
    kw["ue1a_draws"] = None if u is None else np.roll(u, -int(s0))[:max(n, 1)]
    r = cms_joint_ensemble(n_iter=n, seed=seed, **kw)
    out = {k: r[k] for k in ("measured", "ue1a", "ue1b", "ue2_detected", "ue2_undetected", "total")}
    out.update({"m:" + g: a for g, a in r["measured_by"].items()})
    return out


def run(n_iter=N_ITER, seed=SEED, ue1a=None, fly_samples=None, rel_u=None, convention="halfwidth95", rho=0.0,
        dur_sigma=np.log(2.0) / 1.96, classes=None, bootstrap=True, type2="by_class", pod_model="mdl_gated",
        pod_correction=True, fly_shared=False, cms_end=None, mdl_define=None):
    if mdl_define is None:
        pod_fn, mdl = probability_of_detection(technology=TECH, pod_model=pod_model)
    else:
        pod_fn, mdl = probability_of_detection(technology="User Defined", mdl_define=mdl_define, pod_define=0.9,
                                               pod_model=pod_model)
    extra = {}
    if cms_end is not None:             # CMS classes and the Type 1 term are monitored to cms_end only
        cm, cu = H(MON_START, cms_end), H(cms_end, YEAR_END)
        labs = [c for c in dict.fromkeys(CLS_EQUIP.tolist()) if str(c).startswith("CMS/")]
        extra = dict(class_mon_h={c: cm for c in labs}, class_unmon_h={c: cu for c in labs},
                     type1_mon_h=cm, type1_unmon_h=cu)
    ru = REL_U.copy() if rel_u is None else np.asarray(rel_u, float)
    if fly_shared:                      # one error shared by the three passes: the merged event keeps 25 %
        ru[FLY] = FLY_PASS_U
    if ue1a is not None:                # rotate the Type 1a draws so every chunk pairs with its own slice
        ue1a = np.asarray(ue1a, float)
    kw = dict(rate=RATE, duration=DUR, rel_u=ru, is_re=IS_RE, cms_dur_mask=CMS,
              classes=CLS_EQUIP if classes is None else classes, mon_h=MON_H, unmon_h=UNMON_H,
              pod_fn=pod_fn, mdl=mdl, pod_correction=pod_correction, type2=type2, dur_sigma=dur_sigma,
              dur_samples={int(np.flatnonzero(FLY)[0]): fly_samples} if fly_samples is not None else None,
              shared_group=np.where(CMS, "CMS", None), rho=rho, bootstrap=bootstrap, convention=convention,
              carry_undetected=pod_correction, ht_mask=CMS,
              measured_groups=np.where(CMS, "PRE (CMS)", np.where(IS_RE, "RE (operational)", "PRE (flyover)")),
              **extra)
    sizes = [n_iter // CHUNKS + (1 if i < n_iter % CHUNKS else 0) for i in range(CHUNKS)]
    starts = np.cumsum([0] + sizes[:-1])
    _KW.clear(); _KW.update(kw, ue1a=ue1a)
    jobs = [(seed * 100 + i, n, s0) for i, (s0, n) in enumerate(zip(starts, sizes))]
    with mp.Pool(min(CHUNKS, os.cpu_count() or 4)) as pool:
        parts = pool.map(_chunk, jobs)
    D = {k: np.concatenate([p[k] for p in parts]) for k in parts[0]}
    D["ue1"] = D["ue1a"] + D["ue1b"]; D["ue2"] = D["ue2_detected"] + D["ue2_undetected"]
    return D


def summarize(label, D, ref=None):
    t = D["total"] / 1e3
    row = dict(variant=label, total_t=np.median(t), lo_t=np.percentile(t, 2.5), hi_t=np.percentile(t, 97.5),
               mean_t=t.mean(), rel_width=(np.percentile(t, 97.5) - np.percentile(t, 2.5)) / np.median(t))
    for k in ("measured", "ue1", "ue2"):
        a = D[k] / 1e3
        row[f"{k}_t"] = np.median(a); row[f"{k}_lo_t"] = np.percentile(a, 2.5); row[f"{k}_hi_t"] = np.percentile(a, 97.5)
    row["sum_of_component_medians_t"] = row["measured_t"] + row["ue1_t"] + row["ue2_t"]
    row["corr_measured_ue2"] = float(np.corrcoef(D["measured"], D["ue2"])[0, 1])
    if ref is not None:
        row["change_pct"] = 100 * (row["total_t"] / ref - 1)
    return row


def quadrature_from(D):
    """Former Eqs. 10-13 (SI Eqs. S8-S11) applied to the component distributions of an ensemble: sum of medians, quadrature bounds."""
    parts = [D["measured"], D["ue1"], D["ue2"]]
    med = [np.median(p) for p in parts]
    dn = np.sqrt(sum((m - np.percentile(p, 2.5)) ** 2 for m, p in zip(med, parts)))
    up = np.sqrt(sum((np.percentile(p, 97.5) - m) ** 2 for m, p in zip(med, parts)))
    return sum(med) / 1e3, (sum(med) - dn) / 1e3, (sum(med) + up) / 1e3


def main():
    t0 = time.time()
    fly, fly_info = flyover_duration_samples()
    print(f"flyover PRE duration: median {np.median(fly):.0f} h [{np.percentile(fly, 2.5):.0f}, {np.percentile(fly, 97.5):.0f}]"
          f" (notebook: 1711 h [1168, 2642])")
    u1a = type1a_draws(N_ITER)
    u1a_lo = type1a_draws(N_ITER, leak_frequency=LEAK_FREQ / 2)
    u1a_hi = type1a_draws(N_ITER, leak_frequency=LEAK_FREQ * 2)
    u1a_n1000 = type1a_draws(N_ITER, n_inventory=1000)
    u1a_legacy = type1a_draws(N_ITER, legacy=True)
    u1a_apr = type1a_draws(N_ITER, mon_end=CMS_END)
    u1a_q90 = type1a_draws(N_ITER, mdl=MDL_Q90)
    print(f"Type 1a (inventory {N_INV} x {LEAK_FREQ}): median {np.median(u1a)/1e3:.2f} t, mean {u1a.mean()/1e3:.2f} t; "
          f"v1.0 prior: median {np.median(u1a_legacy)/1e3:.1f} t")

    base = dict(ue1a=u1a, fly_samples=fly)
    V = [
        ("A", "Headline: joint ensemble (uncertainty = 95 % half-width, independent errors)", {}),
        ("B", "Rate uncertainty = relative standard deviation", dict(convention="sd")),
        ("C", "Shared CMS calibration error, rho = 0.5", dict(rho=0.5)),
        ("D", "Shared CMS calibration error, rho = 1 (fully systematic)", dict(rho=1.0)),
        ("E", "Flyover error shared by its three passes (25 % on the merged event)", dict(fly_shared=True)),
        ("F", "CMS duration factor 95 % range 0.4-2.5x (lognormal-equivalent, Section S10)",
         dict(dur_sigma=np.log(2.5) / 1.96)),
        ("G", "No resampling of events (no parameter uncertainty in Type 2)", dict(bootstrap=False)),
        ("H", "Type 2 classes by observation kind (CMS / flyover / operational)", dict(classes=CLS_KIND)),
        ("I", "Leak frequency x0.5 (Type 1a)", dict(ue1a=u1a_lo)),
        ("J", "Leak frequency x2 (Type 1a)", dict(ue1a=u1a_hi)),
        ("K", "Inventory 1,000 components (Type 1a)", dict(ue1a=u1a_n1000)),
        ("L", "No Horvitz-Thompson correction (Type 1a only)", dict(pod_correction=False)),
        ("N", "Structural: pooled independent Weibull Type 2 (v1.0 sampling) with the corrected Type 1",
         dict(type2="pooled", classes=np.full(len(EV), "site"))),
        ("O", "Structural: facility flyover PRE not extrapolated (Type 2 from CMS and operational classes only)",
         dict(classes=np.where(FLY, None, CLS_EQUIP))),
        ("P", "Structural: CMS record ends with its last alarm (30 April); CMS classes and Type 1 extrapolated over "
              "May-December", dict(ue1a=u1a_apr, cms_end=CMS_END)),
        ("Q", "Qube MDL of 2 kg/h read as the rate of 90 % of the POD plateau (half-plateau rate 0.2 kg/h)",
         dict(ue1a=u1a_q90, mdl_define=MDL_Q90)),
        ("M", "v1.0 terms in the joint ensemble (generic Type 1 prior, flat POD, pooled Weibull Type 2)",
         dict(ue1a=u1a_legacy, pod_model="flat", pod_correction=False, type2="pooled", classes=np.full(len(EV), "site"))),
    ]
    rows, ref, Dhead = [], None, None
    for key, label, kw in V:
        t1 = time.time()
        D = run(**{**base, **kw})
        r = summarize(f"{key}. {label}", D, ref); r["seconds"] = time.time() - t1
        if key == "A":
            ref, Dhead = r["total_t"], D
            r["change_pct"] = 0.0
            np.save(os.path.join(OUT, "cs2_joint_total.npy"), D["total"])
            np.savez_compressed(os.path.join(OUT, "cs2_joint_headline_draws.npz"), **D)
            q = quadrature_from(D)
            rq = dict(variant="A'. Same draws, Eqs. S8-S11 (former Eqs. 10-13; sum of component medians, quadrature bounds)",
                      total_t=q[0], lo_t=q[1], hi_t=q[2], change_pct=100 * (q[0] / ref - 1),
                      rel_width=(q[2] - q[1]) / q[0])
        rows.append(r); print(f"{r['variant'][:80]:80s} {r['total_t']:8.1f} [{r['lo_t']:.1f}, {r['hi_t']:.1f}]  "
                              f"measured {r['measured_t']:.1f}  ue1 {r['ue1_t']:.1f}  ue2 {r['ue2_t']:.1f}  {r['seconds']:.0f}s", flush=True)
        if key == "A":
            rows.append(rq)
    rows.append(dict(variant="Published v1.0 (Section 3.2): component medians, quadrature", total_t=804.61, lo_t=514.29,
                     hi_t=1864.85, change_pct=100 * (804.61 / ref - 1), rel_width=(1864.85 - 514.29) / 804.61))
    res = pd.DataFrame(rows)
    res.to_csv(os.path.join(OUT, "cs2_joint_ensemble.csv"), index=False)

    # Monte Carlo convergence of the headline (separate from calibration: SI Section S13)
    conv = []
    for n in (1_000, 2_000, 5_000, 10_000, 20_000):
        t1 = time.time(); meds, los, his = [], [], []
        for rep in range(10):                       # 10 independent seeds: MC error = SD across seeds
            u = type1a_draws(n, seed=SEED + 31 * rep) if n != N_ITER or rep else u1a
            t = run(n_iter=n, seed=SEED + 1000 * (rep + 1), ue1a=u, fly_samples=fly)["total"] / 1e3
            meds.append(np.median(t)); los.append(np.percentile(t, 2.5)); his.append(np.percentile(t, 97.5))
        conv.append(dict(iterations=n, total_t=np.mean(meds), lo_t=np.mean(los), hi_t=np.mean(his),
                         mc_sd_median_t=float(np.std(meds, ddof=1)), mc_sd_lo_t=float(np.std(los, ddof=1)),
                         mc_sd_hi_t=float(np.std(his, ddof=1)), seconds_per_run=(time.time() - t1) / 10))
        print(conv[-1], flush=True)
    conv = pd.DataFrame(conv); conv.to_csv(os.path.join(OUT, "cs2_joint_convergence.csv"), index=False)

    with open(os.path.join(OUT, "cs2_joint_ensemble.md"), "w") as f:
        f.write(f"# Case Study 2 joint Monte Carlo ensemble ({N_ITER:,} iterations, {CHUNKS} seeded chunks)\n\n")
        f.write(f"Type 1a inventory {N_INV} components x leak frequency {LEAK_FREQ}; flyover PRE duration median "
                f"{np.median(fly):.0f} h [{np.percentile(fly, 2.5):.0f}, {np.percentile(fly, 97.5):.0f}].\n\n")
        cols = ["variant", "total_t", "lo_t", "hi_t", "mean_t", "rel_width", "measured_t", "ue1_t", "ue2_t",
                "sum_of_component_medians_t", "corr_measured_ue2", "change_pct"]
        f.write(res[[c for c in cols if c in res]].round(2).to_markdown(index=False) + "\n\n")
        f.write("## Monte Carlo convergence (headline)\n\n" + conv.round(3).to_markdown(index=False) + "\n\n")
        f.write(f"Run: {time.time() - t0:.0f} s, {platform.machine()}, {os.cpu_count()} cores.\n")
    print(res.round(1).to_string()); print(f"total {time.time() - t0:.0f} s")


if __name__ == "__main__":
    main()
