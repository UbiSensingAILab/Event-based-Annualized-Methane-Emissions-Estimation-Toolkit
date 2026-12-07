"""Case Study 2 sensitivity analyses (round 1 comment 2; round 2 main comments 2 and 4).

Every scenario re-runs the FULL joint Monte Carlo ensemble of cs2_joint_ensemble.py (measured events with their
errors, Type 1a/1b, class-stratified Type 2 re-derived from the perturbed events, all summed per iteration), because
the flyover-PRE duration feeds the measured term AND the occupancy of the extrapolated flyover class.

Scenario groups
  A. Duration-model assumptions for the flyover-only PRE (re-simulated with sample_conditional_duration; its
     duration samples enter the ensemble): p_max of the null-repair rate (Fox et al. 2021 Eq. S1), the per-day
     misreading of NRR used by EAMEET v1.0 before the first revision, LPR halved/doubled, the succeeding cap (end of
     monitored window vs last detection + 90 d), and the validity (POD) of the null detections.
  B. CMS duration factor: 95 % of factors within 0.5-2x vs 0.4-2.5x.
  C. Structural: leave the flyover PRE out; cap its duration at 60 d. Caps of 7, 14 and 30 d (used before this
     revision) are shorter than the 44-d detection span and cannot satisfy the single-event constraint of Section S3,
     so they are no longer evaluated.

Writes cs2_outputs/cs2_sensitivity.{csv,md,png}.
"""
import os, sys, multiprocessing as mp
try: mp.set_start_method("fork", force=True)
except RuntimeError: pass
import numpy as np, pandas as pd, matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

HERE = os.path.dirname(os.path.abspath(__file__))
APP  = os.path.join(os.path.dirname(HERE), "EAMEET_v1")
OUT  = os.path.join(HERE, "cs2_outputs")
sys.path.insert(0, APP)
from simulations import simulate_below_mdl, extrapolation, sample_conditional_duration, null_repair_rate
from utils import fitting_distribution

# ---- CONFIG (mirrors the notebook CONFIG cell) ----
MEASURED_START = pd.Timestamp("2024-01-01 00:00:00"); MEASURED_END = pd.Timestamp("2024-07-31 23:59:59")
BOOT_START     = pd.Timestamp("2024-08-01 00:00:00"); YEAR_END     = pd.Timestamp("2024-12-31 23:59:59")
CMS_DUR_MULT   = (0.5, 2.0); CMS_TECH = "Qube"; CONSIDER_WIND = False
UNC_PCT        = {"CMS": 0.40, "Flyover": 0.25, "Operational": 0.30}   # relative quantification uncertainty (Eq. 6)
MC_MEASURED    = 10_000; BOOT_FIT = "weibull"; MC_BOOT = 10_000; SEED_UE = 99
LPR = 0.006; P_MAX = 0.25; VISIT_INTERVAL_DAYS = 7; LEAKS_PER_SITE = 10; NULL_POD = {"ogi": 0.9, "flyover": 0.9}
N_DUR_SIM = 100_000; SND_EXTENSION_DAYS = 90

BASE = pd.read_csv(os.path.join(HERE, "emission_events_case_study_2.csv"))
FLY_IDX = BASE.index[BASE["start_end_simulated"].astype(bool)]
assert len(FLY_IDX) == 1, "expected exactly one flyover-only PRE"
Q_MAX_PRE = float(BASE.loc[BASE.event_type == "PRE", "rate"].max())

# Null-detection chain (nearest first) from the observation workbook
xls = pd.ExcelFile(os.path.join(HERE, "Data_from_case_study_2.xlsx"))
ogi, fly = xls.parse("OGI"), xls.parse("Flyover")
_nulls = ([(pd.to_datetime(r["survey time"]), "ogi") for _, r in ogi.iterrows() if not bool(r["detection"])] +
          [(pd.to_datetime(r["survey time"]), "flyover") for _, r in fly.iterrows() if not bool(r["detection"])])


def resim_flyover(events, p_max=P_MAX, lpr=LPR, cap="measured_end", pod=None, nrr_interval_days=VISIT_INTERVAL_DAYS,
                  nrr_override=None):
    """Re-simulate the flyover-only PRE duration under alternative assumptions and adopt the median."""
    e = events.copy(); i = FLY_IDX[0]; row = e.loc[i]
    t_first, t_last = pd.to_datetime(row["first_detection"]), pd.to_datetime(row["last_detection"])
    pod = NULL_POD if pod is None else {"ogi": pod, "flyover": pod}
    chain = sorted([(t, pod[k]) for t, k in _nulls if t < t_first], key=lambda x: x[0], reverse=True)
    t_pnd, pnd_pod = chain[0]; fallbacks = chain[1:]
    t_snd = MEASURED_END if cap == "measured_end" else t_last + pd.Timedelta(days=SND_EXTENSION_DAYS)
    rate = float(row["rate"])
    nrr = nrr_override if nrr_override is not None else null_repair_rate(
        lpr, rate, Q_MAX_PRE, p_max=p_max, visit_interval_days=VISIT_INTERVAL_DAYS, leaks_per_site=LEAKS_PER_SITE)
    r = sample_conditional_duration(t_first, t_last, t_pnd, t_snd, LPR=lpr, NRR=nrr, N=N_DUR_SIM, seed=0,
                                    pnd_pod=pnd_pod, pnd_fallbacks=fallbacks, pnd_floor=MEASURED_START,
                                    nrr_interval_days=nrr_interval_days)
    return np.asarray(r["dur_samples"], float), nrr


import cs2_joint_ensemble as J                                   # noqa: E402
_U1A = None


def annualize(dur_samples, cms_mult=CMS_DUR_MULT, drop_flyover=False):
    """Joint ensemble with the flyover PRE duration drawn from `dur_samples` (headline settings otherwise)."""
    global _U1A
    if _U1A is None:
        _U1A = J.type1a_draws(J.N_ITER)
    kw = dict(ue1a=_U1A, dur_sigma=np.log(cms_mult[1]) / 1.96)
    if drop_flyover:
        kw.update(fly_samples=np.zeros(1), classes=np.where(J.FLY, None, J.CLS_EQUIP))
    else:
        kw.update(fly_samples=np.asarray(dur_samples, float))
    D = J.run(**kw)
    out = {}
    for k in ("measured", "ue1", "ue2", "total"):
        a = D[k]
        out[k.upper()] = float(np.median(a)); out[k.upper() + "_lo"] = float(np.percentile(a, 2.5))
        out[k.upper() + "_hi"] = float(np.percentile(a, 97.5))
    fly_q = 0.0 if drop_flyover else float(J.RATE[J.FLY][0])
    ds = np.zeros(1) if drop_flyover else np.asarray(dur_samples, float)
    out.update(FLY=fly_q * float(np.median(ds)), FLY_lo=fly_q * float(np.percentile(ds, 2.5)),
               FLY_hi=fly_q * float(np.percentile(ds, 97.5)), FLY_dur_h=float(np.median(ds)))
    return out


SCENARIOS = [  # (group, label, flyover-duration builder -> (samples, NRR), cms_mult, drop_flyover)
    ("baseline", "Baseline (p_max 0.25, V 7 d, cap 31 Jul, POD 0.9, CMS 0.5-2x)", lambda: resim_flyover(BASE), CMS_DUR_MULT, False),
    ("A", "p_max = 0 (no size-dependent repair)",            lambda: resim_flyover(BASE, p_max=0.0), CMS_DUR_MULT, False),
    ("A", "p_max = 0.05",                                    lambda: resim_flyover(BASE, p_max=0.05), CMS_DUR_MULT, False),
    ("A", "p_max = 0.10",                                    lambda: resim_flyover(BASE, p_max=0.10), CMS_DUR_MULT, False),
    ("A", "p_max = 0.50",                                    lambda: resim_flyover(BASE, p_max=0.50), CMS_DUR_MULT, False),
    ("A", "NRR read as per-day probability (p_max 0.5; EAMEET v1.0 before revision)",
          lambda: resim_flyover(BASE, p_max=0.50, nrr_interval_days=1.0), CMS_DUR_MULT, False),
    ("A", "LPR x 0.5 (0.003 d^-1)",                          lambda: resim_flyover(BASE, lpr=0.003), CMS_DUR_MULT, False),
    ("A", "LPR x 2 (0.012 d^-1)",                            lambda: resim_flyover(BASE, lpr=0.012), CMS_DUR_MULT, False),
    ("A", "Cap = last detection + 90 d",                     lambda: resim_flyover(BASE, cap="extension"), CMS_DUR_MULT, False),
    ("A", "Null-detection POD = 1.0 (hard bounds)",          lambda: resim_flyover(BASE, pod=1.0), CMS_DUR_MULT, False),
    ("A", "Null-detection POD = 0.5",                        lambda: resim_flyover(BASE, pod=0.5), CMS_DUR_MULT, False),
    ("B", "CMS duration factor 0.4-2.5x",                    lambda: resim_flyover(BASE), (0.4, 2.5), False),
    ("C", "Drop flyover PRE (leave-one-out)",                lambda: (np.zeros(1), np.nan), CMS_DUR_MULT, True),
    ("C", "Cap flyover duration at 60 d",
          lambda: (lambda d, n: (np.minimum(d, 60 * 24.0), n))(*resim_flyover(BASE)), CMS_DUR_MULT, False),
]

if __name__ == "__main__":
    rows = []
    for grp, label, build, cms_mult, drop in SCENARIOS:
        ds, nrr = build()
        res = annualize(ds, cms_mult, drop_flyover=drop)
        rows.append({"group": grp, "scenario": label, "NRR": nrr, **res})
        print(f"[{grp}] {label:70s} FLY {res['FLY']/1000:6.1f} t  TOTAL {res['TOTAL']/1000:7.1f} t "
              f"[{res['TOTAL_lo']/1000:.0f}, {res['TOTAL_hi']/1000:.0f}]", flush=True)

    df = pd.DataFrame(rows)
    for c in ["FLY", "FLY_lo", "FLY_hi", "MEASURED", "MEASURED_lo", "MEASURED_hi", "UE1", "UE2", "TOTAL", "TOTAL_lo", "TOTAL_hi"]:
        df[c + "_t"] = df[c] / 1000
    df.to_csv(os.path.join(OUT, "cs2_sensitivity.csv"), index=False)

    base = df.iloc[0]
    L = ["| Scenario | NRR per visit | Flyover PRE duration (h, median) | Flyover PRE (t), 95 % interval | Measured RE+PRE (t) | Annual total (t), 95 % interval | Change in total |",
         "|---|---|---|---|---|---|---|"]
    for _, r in df.iterrows():
        nrr = "-" if not np.isfinite(r["NRR"]) else f"{r['NRR']:.3f}"
        L.append(f"| {r['scenario']} | {nrr} | {r['FLY_dur_h']:,.0f} | {r['FLY_t']:.1f} [{r['FLY_lo_t']:.1f}, {r['FLY_hi_t']:.1f}] | "
                 f"{r['MEASURED_t']:.1f} | {r['TOTAL_t']:.1f} [{r['TOTAL_lo_t']:.0f}, {r['TOTAL_hi_t']:.0f}] | "
                 f"{(r['TOTAL'] / base['TOTAL'] - 1) * 100:+.0f} % |")
    open(os.path.join(OUT, "cs2_sensitivity.md"), "w").write("\n".join(L) + "\n")
    print("\n" + "\n".join(L))

    x = np.arange(len(df)); fig, ax = plt.subplots(figsize=(12, 5.5))
    tot = df["TOTAL_t"].to_numpy()
    ax.errorbar(x, tot, yerr=[tot - df["TOTAL_lo_t"].to_numpy(), df["TOTAL_hi_t"].to_numpy() - tot], fmt="o", color="k",
                capsize=4, lw=1.1, label="annual total: ensemble median and 95 % interval")
    ax.plot(x, df["MEASURED_t"], "s", color="#DD8452", label="measured RE + PRE (median)")
    for xi, t in zip(x, tot):
        ax.text(xi + 0.12, t, f"{t:,.0f}", va="center", fontsize=8)
    short = [s.split(" (")[0] if len(s) > 34 else s for s in df["scenario"]]
    ax.set_xticks(x); ax.set_xticklabels(short, rotation=35, ha="right", fontsize=8)
    ax.set_ylabel("Emissions (tonnes)"); ax.set_title("Case Study 2: sensitivity of the annual total (joint ensemble)")
    ax.legend(fontsize=8, loc="upper right"); fig.tight_layout()
    fig.savefig(os.path.join(OUT, "cs2_sensitivity.png"), dpi=150)
    print("\nwrote cs2_outputs/cs2_sensitivity.{csv,md,png}")
