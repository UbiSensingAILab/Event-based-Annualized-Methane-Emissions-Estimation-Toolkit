"""
Case Study 2: dependence between event rate and duration, and the effect of joint (paired or
class-stratified) sampling on the unmonitored-period (Type 2) extrapolation.

Reviewer comment 4: independently sampling pooled rate and duration distributions can create
combinations unsupported by the observed emission mechanisms; histograms alone do not establish
independence. This script (i) reports the paired rate-duration statistics of both case studies,
(ii) draws the paired scatter figure. The effect of the sampling scheme on the annual total is computed in
the joint ensemble (cs2_joint_ensemble.py, variants of Table S16).

Outputs: cs2_outputs/rate_duration_pair_statistics.csv, cs2_outputs/cs2_joint_sampling.md,
cs2_outputs/rate_duration_pairs.png
"""
import os, sys
import numpy as np, pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from scipy.stats import spearmanr
import multiprocessing as mp
try:
    mp.set_start_method("fork", force=True)
except RuntimeError:
    pass
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "EAMEET_v1"))

OUT = "cs2_outputs"; os.makedirs(OUT, exist_ok=True)
MEASURED_START, MEASURED_END = pd.Timestamp("2024-01-01 00:00:00"), pd.Timestamp("2024-07-31 23:59:59")
BOOT_START, YEAR_END = pd.Timestamp("2024-08-01 00:00:00"), pd.Timestamp("2024-12-31 23:59:59")


ev = pd.read_csv("emission_events_case_study_2.csv")
rates = ev["rate"].to_numpy(float); durs = ev["duration"].to_numpy(float)
obs_hours = (MEASURED_END - MEASURED_START).total_seconds() / 3600

# ------------------------------------------------------------------ paired statistics
cs1 = pd.read_csv("CM_emission_events.csv")
stats = []
def _row(label, r, d):
    rho, p = spearmanr(r, d)[:2]
    stats.append(dict(sample=label, n=len(r), spearman_rho=rho, p_value=p,
                      rate_median=np.median(r), duration_median_h=np.median(d)))
_row("CS2: all events (RE + PRE)", rates, durs)
cms = ev[ev.obs_kind == "CMS"]; _row("CS2: CMS-derived PREs", cms.rate.values, cms.duration.values)
for eq, g in cms.groupby("equipment_of_record"):
    if len(g) >= 5: _row(f"CS2: CMS PREs, {eq}", g.rate.values, g.duration.values)
_row("CS1: Carbon Mapper events", cs1.rate.values, cs1.duration.values)
stats_df = pd.DataFrame(stats)

# ------------------------------------------------------------------ outputs
# The former comparison of pooled / paired / class-stratified Type 2 sampling (combined with the v1.0 quadrature
# total of the retired notebook) is superseded by the joint-ensemble variants of cs2_joint_ensemble.py
# (Table S16: pooled independent sampling, class-stratified headline, flyover class excluded).
stats_df.to_csv(f"{OUT}/rate_duration_pair_statistics.csv", index=False)
with open(f"{OUT}/cs2_joint_sampling.md", "w") as f:
    f.write("## Paired rate-duration statistics (Spearman)\n\n" + stats_df.round(3).to_markdown(index=False) + "\n\n"
            "Effect of the Type 2 sampling scheme on the Case Study 2 total: see cs2_joint_ensemble.md.\n")
print(stats_df.round(3).to_string(index=False))

# ------------------------------------------------------------------ figure
fig, axes = plt.subplots(1, 2, figsize=(10.5, 4.6))
ax = axes[0]
mk = {"CMS": ("o", "tab:blue"), "Operational": ("s", "tab:orange"), "Flyover": ("*", "tab:red")}
for kind, g in ev.groupby("obs_kind"):
    m, c = mk.get(kind, ("o", "grey"))
    ax.scatter(g.rate, g.duration, marker=m, s=160 if kind == "Flyover" else 28, c=c, alpha=0.8,
               label=f"{kind} ({'PRE' if kind != 'Operational' else 'RE'}, n={len(g)})")
r1 = stats_df[stats_df["sample"] == "CS2: CMS-derived PREs"].iloc[0]; r0 = stats_df.iloc[0]
ax.set_xscale("log"); ax.set_yscale("log"); ax.set_xlabel("event rate (kg h$^{-1}$)"); ax.set_ylabel("event duration (h)")
ax.set_title("(a) Case Study 2, Site A", loc="left")
ax.text(0.03, 0.03, f"CMS PREs: Spearman ρ = {r1.spearman_rho:+.2f} (p = {r1.p_value:.2f})\n"
        f"all events: ρ = {r0.spearman_rho:+.2f} (p = {r0.p_value:.3f})", transform=ax.transAxes, fontsize=8.5,
        va="bottom", bbox=dict(fc="white", ec="0.7"))
ax.legend(fontsize=8, loc="upper left"); ax.grid(alpha=0.3, which="both", lw=0.4)
ax = axes[1]
r2 = stats_df[stats_df["sample"] == "CS1: Carbon Mapper events"].iloc[0]
ax.scatter(cs1.rate, cs1.duration, s=10, c="tab:green", alpha=0.5)
ax.set_xscale("log"); ax.set_yscale("log"); ax.set_xlabel("event rate (kg h$^{-1}$)"); ax.set_ylabel("event duration (h)")
ax.set_title("(b) Case Study 1, Carbon Mapper events", loc="left")
ax.text(0.03, 0.03, f"n = {int(r2.n)}: Spearman ρ = {r2.spearman_rho:+.2f} (p = {r2.p_value:.1e})",
        transform=ax.transAxes, fontsize=8.5, va="bottom", bbox=dict(fc="white", ec="0.7"))
ax.grid(alpha=0.3, which="both", lw=0.4)
fig.tight_layout(); fig.savefig(f"{OUT}/rate_duration_pairs.png", dpi=200)
print("figure written")
