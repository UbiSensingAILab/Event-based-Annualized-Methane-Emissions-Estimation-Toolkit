"""Figure 7 (Case Study 2 breakdown) from the joint Monte Carlo ensemble (cs2_joint_ensemble.py).

Bars: ensemble median of each term; whiskers: 2.5 / 97.5 percentiles of that term. The TOTAL bar is the median and
95 % interval of the ensemble of totals (it is NOT the sum of the bars: medians of skewed terms do not add).
Writes cs2_outputs/cs2_emissions_breakdown.png.
"""
import os
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

HERE = os.path.dirname(os.path.abspath(__file__)); OUT = os.path.join(HERE, "cs2_outputs")
D = np.load(os.path.join(OUT, "cs2_joint_headline_draws.npz"))
terms = [("RE", D["m:RE (operational)"]), ("PRE (CMS)", D["m:PRE (CMS)"]), ("PRE (flyover)", D["m:PRE (flyover)"]),
         ("UE (Type 1)", D["ue1a"] + D["ue1b"]), ("UE (Type 2)", D["ue2_detected"] + D["ue2_undetected"]),
         ("Total", D["total"])]
labels = [t for t, _ in terms]
vals = np.array([np.median(a) for _, a in terms]) / 1e3
lo = np.array([np.percentile(a, 2.5) for _, a in terms]) / 1e3
hi = np.array([np.percentile(a, 97.5) for _, a in terms]) / 1e3
colors = ["#4C72B0", "#DD8452", "#CC6677", "#C44E52", "#8172B3", "#555555"]

fig, ax = plt.subplots(figsize=(9, 5.5))
ax.bar(labels, vals, color=colors, yerr=np.vstack([vals - lo, hi - vals]), capsize=6, edgecolor="black")
ax.set_ylabel("Emissions (tonnes)"); ax.set_ylim(0, hi.max() * 1.15)
ax.tick_params(axis="x", labelsize=10)
for x in range(len(terms)):
    ax.text(x, hi[x] + 0.015 * hi.max() * 1.15, f"{vals[x]:,.1f}\n[{lo[x]:,.1f}, {hi[x]:,.1f}]", ha="center", va="bottom", fontsize=9)
fig.tight_layout()
for ext, kw in (("png", {"dpi": 600}), ("pdf", {}), ("svg", {})):
    fig.savefig(os.path.join(OUT, f"cs2_emissions_breakdown.{ext}"), bbox_inches="tight", **kw)
for l, v, a, b in zip(labels, vals, lo, hi):
    print(f"{l.replace(chr(10), ' '):55s} {v:8.2f} [{a:.2f}, {b:.2f}]")
