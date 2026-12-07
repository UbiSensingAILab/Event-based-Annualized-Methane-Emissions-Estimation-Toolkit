"""
Case Study 2: does reduced monitoring coverage produce appropriately wider uncertainty? (reviewer comment 7)

The monitored period of Site A is truncated at the end of month 1, 2, ..., 7 (the data cover 1 January to
31 July 2024). Events observed before the cut-off are kept (clipped to it; the flyover-only PRE keeps its
detection-conditioned duration capped at the cut-off), the below-MDL simulation runs over the monitored
gap hours, and the remainder of the year is extrapolated with the alternating renewal process. The
event occupancy, the fitted rate/duration distributions and the measured bands are recomputed for each
cut-off. Reports the annual total, its 95 % interval and the relative width.

Since v1.0.3 every cut-off runs the joint Monte Carlo ensemble of cs2_joint_ensemble.py (median and 2.5/97.5
percentiles of the ensemble of totals). Monte Carlo convergence: cs2_joint_ensemble.py.
Outputs: cs2_outputs/cs2_coverage_sweep.{csv,md,png}
"""
import os, sys, time, platform, multiprocessing as mp
try: mp.set_start_method("fork", force=True)
except RuntimeError: pass
import numpy as np, pandas as pd, matplotlib
matplotlib.use("Agg"); import matplotlib.pyplot as plt
HERE = os.path.dirname(os.path.abspath(__file__)); APP = os.path.join(os.path.dirname(HERE), "EAMEET_v1")
OUT = os.path.join(HERE, "cs2_outputs"); sys.path.insert(0, APP)
from simulations import simulate_below_mdl, extrapolation
from annualize import site_level_episodes   # site occupancy = union of event hours (round-2 minor 1)
from utils import fitting_distribution

YEAR_START = pd.Timestamp("2024-01-01 00:00:00"); YEAR_END = pd.Timestamp("2024-12-31 23:59:59")
CMS_DUR_MULT = (0.5, 2.0); CMS_TECH = "Qube"; UNC_PCT = {"CMS": 0.40, "Mixed": 0.40, "Flyover": 0.25, "Operational": 0.30}
BOOT_FIT = "weibull"; SEED_UE = 99
BASE = pd.read_csv(os.path.join(HERE, "emission_events_case_study_2.csv"))
BASE["st"] = pd.to_datetime(BASE["startTime"], format="ISO8601"); BASE["en"] = pd.to_datetime(BASE["endTime"], format="ISO8601")


import cs2_joint_ensemble as J                                   # noqa: E402
from annualize import cms_joint_ensemble                         # noqa: E402
from utils import probability_of_detection                       # noqa: E402
FLY_DETECTIONS = [(pd.Timestamp("2024-05-22 19:40"), 153.43), (pd.Timestamp("2024-06-22 19:40"), 164.75),
                  (pd.Timestamp("2024-07-05 19:14"), 138.56)]          # FLY-2..4 (detection time, kg/h)


def annualize(events, mon_end, mc=10_000, seed=SEED_UE):
    """Joint Monte Carlo ensemble (cs2_joint_ensemble settings) for a monitored period truncated at `mon_end`."""
    ev = events.reset_index(drop=True); mon_h = (mon_end - YEAR_START).total_seconds() / 3600
    unmon_h = (YEAR_END - mon_end).total_seconds() / 3600
    cms = ev["obs_kind"].eq("CMS").to_numpy(); fly = ev["start_end_simulated"].astype(bool).to_numpy()
    is_re = ev["event_type"].eq("RE").to_numpy()
    cls = np.where(cms, "CMS/" + ev["equipment_of_record"], np.where(is_re, "Operational", "Flyover"))
    e1 = ev.copy(); e1["source"] = "A"
    e1["start_time"] = e1["st"].dt.strftime("%Y-%m-%d %H:%M:%S"); e1["end_time"] = e1["en"].dt.strftime("%Y-%m-%d %H:%M:%S")
    e1["quantity"] = ev["rate"] * ev["duration"]
    np.random.seed(seed)
    r = simulate_below_mdl(e1, YEAR_START, mon_end, mc_iterations=mc, technologies=[CMS_TECH], pod_model="mdl_gated",
                           n_inventory=J.N_INV, leak_frequency=J.LEAK_FREQ, exclude_observed_events=False, return_draws=True)
    dur_samples = None
    if fly.any():   # flyover PRE re-simulated from the detections made before the cut-off, bounded by the cut-off
        det = [(t, q) for t, q in FLY_DETECTIONS if t <= mon_end]
        q_fly = float(np.mean([q for _, q in det]))
        ev.loc[fly, "rate"] = q_fly; ev.loc[fly, "uncertainties"] = q_fly * 0.25 / np.sqrt(len(det))
        dur_samples = {int(np.flatnonzero(fly)[0]): J.flyover_duration_samples(t_last=det[-1][0], t_snd=mon_end, rate=q_fly)[0]}
    pod_fn, mdl = probability_of_detection(technology=CMS_TECH, pod_model="mdl_gated")
    D = cms_joint_ensemble(ev["rate"].to_numpy(float), ev["duration"].to_numpy(float),
                           (ev["uncertainties"] / ev["rate"]).to_numpy(float), is_re, cms, cls, mon_h, unmon_h,
                           n_iter=mc, seed=seed, ue1a_draws=np.asarray(r[9], float), pod_fn=pod_fn, mdl=mdl,
                           dur_sigma=np.log(CMS_DUR_MULT[1]) / 1.96, dur_samples=dur_samples,
                           convention="halfwidth95", ht_mask=cms)
    S = D["summary"]
    return dict(measured=S["measured"]["median"], ue1=S["ue1"]["median"], ue2=S["ue2"]["median"],
                phi=min(1.0, float(site_level_episodes(pd.DataFrame(dict(startTime=ev["st"], endTime=ev["en"], rate=ev["rate"])), YEAR_START, mon_end)["duration"].sum()) / mon_h), total=S["total"]["median"],
                total_lo=S["total"]["lo"], total_hi=S["total"]["hi"], n_events=len(ev))


def truncate(cut):
    ev = BASE[BASE["st"] < cut].copy()
    over = ev["en"] > cut
    ev.loc[over, "en"] = cut; ev["duration"] = (ev["en"] - ev["st"]).dt.total_seconds() / 3600
    ev["quantity"] = ev["rate"] * ev["duration"]
    for c in ("sim_duration_lo", "sim_duration_hi"):
        ev[c] = np.minimum(ev[c].astype(float), ev["duration"]) if c in ev else np.nan
    ev["sim_duration_hi"] = np.where(ev["start_end_simulated"].astype(bool), np.minimum(BASE.loc[ev.index, "sim_duration_hi"].astype(float), ev["duration"]), np.nan)
    ev["sim_duration_lo"] = np.where(ev["start_end_simulated"].astype(bool), np.minimum(BASE.loc[ev.index, "sim_duration_lo"].astype(float), ev["duration"]), np.nan)
    return ev


if __name__ == "__main__":
    rows = []
    for months in range(1, 8):
        cut = (YEAR_START + pd.DateOffset(months=months)) - pd.Timedelta(seconds=1)
        ev = truncate(cut); r = annualize(ev, cut)
        rows.append(dict(months=months, monitored_end=cut.date(), n_events=r["n_events"], phi=r["phi"],
                         measured_t=r["measured"] / 1000, ue1_t=r["ue1"] / 1000, ue2_t=r["ue2"] / 1000,
                         total_t=r["total"] / 1000, lo_t=r["total_lo"] / 1000, hi_t=r["total_hi"] / 1000,
                         rel_width=(r["total_hi"] - r["total_lo"]) / r["total"], ue2_share=r["ue2"] / r["total"]))
        print(rows[-1], flush=True)
    df = pd.DataFrame(rows); df.to_csv(os.path.join(OUT, "cs2_coverage_sweep.csv"), index=False)
    L = ["| Months monitored | Events | Occupancy | Measured (t) | Type 1 UE (t) | Type 2 UE (t) | Annual total (t) [95 % interval] | Relative width | Type 2 share |", "|---|---|---|---|---|---|---|---|---|"]
    for _, r in df.iterrows():
        L.append(f"| {r.months} (to {r.monitored_end}) | {r.n_events} | {r.phi:.3f} | {r.measured_t:.1f} | {r.ue1_t:.1f} | {r.ue2_t:.1f} | {r.total_t:.1f} [{r.lo_t:.0f}, {r.hi_t:.0f}] | {r.rel_width:.2f} | {r.ue2_share:.0%} |")
    open(os.path.join(OUT, "cs2_coverage_sweep.md"), "w").write("\n".join(L) + "\n"); print("\n".join(L))
    fig, ax = plt.subplots(figsize=(7, 4)); ax.errorbar(df.months, df.total_t, yerr=[df.total_t - df.lo_t, df.hi_t - df.total_t], fmt="o-", capsize=4)
    ax2 = ax.twinx(); ax2.plot(df.months, df.rel_width, "s--", color="C3"); ax2.set_ylabel("relative width of 95 % interval", color="C3")
    ax.set_xlabel("months of CMS monitoring (remainder extrapolated)"); ax.set_ylabel("annual total (t), 95 % interval")
    fig.tight_layout(); fig.savefig(os.path.join(OUT, "cs2_coverage_sweep.png"), dpi=150)

    # Monte Carlo convergence of the joint ensemble: cs2_joint_ensemble.py -> cs2_outputs/cs2_joint_convergence.csv
