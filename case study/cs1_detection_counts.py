"""
Case Study 1: contribution of sources detected on only one or two dates (reviewer round 3, comment 3).

Re-runs the headline joint ensemble of cs1_joint_ensemble.py (same seed and iterations, so the basin total is
reproduced exactly) and sums PRE + UE within each iteration over groups of sources defined by the number of dates
with a detected plume in 2024 (Carbon Mapper detection_date_count; cross-checked against the distinct detection
dates in CM_emissions_observation.csv) and by observing platform (GAO campaign only vs. also seen by a satellite).
Group totals are additive within an iteration, so the share of a group is the mean of its total over the mean of
the basin total; the median and 2.5th/97.5th percentiles of the group total and of its per-iteration share are also
written.

Output: cs1_outputs/cs1_detection_count_contribution.{csv,md}
Usage (from the 'case study' folder):  python cs1_detection_counts.py [n_outer]
"""
import os, sys
import multiprocessing as mp
import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
from cs1_joint_ensemble import load_case, build_occupancy, run_ensemble, OUT   # noqa: E402


def main(n_outer=10_000):
    case = load_case(); occ = build_occupancy(case, 0.9)
    _, _, pre, ue = run_ensemble(0.9, n_outer, seed=2024, case=case, occ=occ)
    tot = pre + ue; basin = tot.sum(axis=1)
    print(f"basin total {np.median(basin)/1e9:.3f} Tg [{np.percentile(basin, 2.5)/1e9:.3f}, {np.percentile(basin, 97.5)/1e9:.3f}]")
    k = case["k_all"]; m = case["m_all"]
    eo = pd.read_csv(os.path.join(HERE, "CM_emissions_observation.csv"), parse_dates=["observation_time"])
    det = eo[eo.detection]
    k_obs = det.assign(d=det.observation_time.dt.date).groupby("source").d.nunique().reindex(case["sources"]).to_numpy(float)
    gao_only = det.groupby("source").platform.agg(lambda s: set(s) == {"GAO"} if "GAO" in set(eo.platform) else False)
    plat = det.groupby("source").platform.agg(lambda s: ",".join(sorted(set(map(str, s))))).reindex(case["sources"])
    print("platform labels:", sorted(set(eo.platform.astype(str))))
    print("detection_date_count vs distinct detection dates in the observation table: equal for",
          int(np.sum(k == k_obs)), "of", len(k), "sources")
    groups = [("Detected on 1 date", k == 1), ("Detected on 2 dates", k == 2), ("Detected on 1 or 2 dates", k <= 2),
              ("Detected on 3 or more dates", k >= 3),
              ("Observed on 1 date (detected on that date)", m == 1),
              ("All sources", np.ones(len(k), bool))]
    rows = []
    for name, mask in groups:
        g = tot[:, mask].sum(axis=1); gp = pre[:, mask].sum(axis=1); gu = ue[:, mask].sum(axis=1); sh = g / basin
        rows.append(dict(group=name, n_sources=int(mask.sum()), share_of_sources_pct=100 * mask.mean(),
                         total_Tg_median=np.median(g) / 1e9, total_Tg_lo=np.percentile(g, 2.5) / 1e9,
                         total_Tg_hi=np.percentile(g, 97.5) / 1e9, total_Tg_mean=g.mean() / 1e9,
                         PRE_Tg_mean=gp.mean() / 1e9, UE_Tg_mean=gu.mean() / 1e9,
                         share_of_total_pct=100 * g.mean() / basin.mean(),
                         share_median_pct=100 * np.median(sh), share_lo_pct=100 * np.percentile(sh, 2.5),
                         share_hi_pct=100 * np.percentile(sh, 97.5),
                         median_observation_dates=float(np.median(m[mask]))))
    df = pd.DataFrame(rows)
    os.makedirs(OUT, exist_ok=True)
    df.to_csv(os.path.join(OUT, "cs1_detection_count_contribution.csv"), index=False)
    with open(os.path.join(OUT, "cs1_detection_count_contribution.md"), "w") as f:
        f.write(f"Case Study 1 headline ensemble ({n_outer:,} iterations, seed 2024): contribution by number of detection "
                f"dates. Basin total {np.median(basin)/1e9:.3f} Tg [{np.percentile(basin, 2.5)/1e9:.3f}, "
                f"{np.percentile(basin, 97.5)/1e9:.3f}], mean {basin.mean()/1e9:.3f} Tg.\n\n"
                + df.round(3).to_markdown(index=False) + "\n")
    print(df.round(3).to_string())
    # cross-tab used in the text
    print(pd.crosstab(pd.Series(np.minimum(k, 3), name="k (3 = 3+)"), plat.to_numpy()))


if __name__ == "__main__":
    try:
        mp.set_start_method("fork", force=True)
    except RuntimeError:
        pass
    main(int(sys.argv[1]) if len(sys.argv) > 1 else 10_000)
