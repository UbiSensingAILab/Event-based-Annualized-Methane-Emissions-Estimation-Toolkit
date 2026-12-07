"""
Figure S9 (round-2 main comment 4): event construction and duration sampling for one Case Study 1 source, drawn from
the released event table (CM_emission_events.csv) and the observation table (CM_emissions_observation.csv).
The two EMIT detections of 27 January and 4 February 2024 are merged into ONE partially resolved event (the
null-detection-free interval between them makes them observations of the same emission). The duration of that event
is sampled with the headline model of Section 3.1 (detection-conditioned onset / cessation, every null detection a
soft bound valid with the POD of its platform at the event rate).
Output: cs1_outputs/FigureS9_event_example.png and the numbers quoted in the caption (printed).
"""
import os
import numpy as np, pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.dates as mdates
import cs1_joint_ensemble as m

HERE = os.path.dirname(os.path.abspath(__file__)); OUT = os.path.join(HERE, "cs1_outputs")
PLUMES = ("emi20240127t195904p13008-B", "emi20240204t165003p11008-A")

case = m.load_case(); ev = case["ev"]
i = int(np.flatnonzero(ev.merged_from.str.contains(PLUMES[0]).to_numpy())[0])
e = ev.iloc[i]; src = e.sourceLocation
eo = pd.read_csv(os.path.join(HERE, "CM_emissions_observation.csv"), parse_dates=["observation_time"])
o = eo[eo.source == src].sort_values("observation_time")
det, nul = o[o.detection], o[~o.detection]

# headline duration model for this event: draws of onset / cessation (hours before first / after last detection)
rng = np.random.default_rng(1)
pods = m.null_pod(case, case["ev_rate"]); sf = case["soft"]
N = 20_000
sl = lambda a: np.repeat(a[i:i + 1], N, axis=0)
before = m._soft_room(sl(sf["back_d"]), sl(pods["back"]), np.repeat(sf["back_fb"][i], N), rng)
after = m._soft_room(sl(sf["fwd_d"]), sl(pods["fwd"]), np.repeat(sf["fwd_fb"][i], N), rng)
a = m._trunc_exp(np.repeat(case["lam_back"][i], N), before, rng)
b = m._trunc_exp(np.repeat(case["lam_off"][i], N), after, rng)
t_first, t_last = pd.Timestamp(e.first_detection), pd.Timestamp(e.last_detection)
start = np.maximum((t_first - m.YEAR_START).total_seconds() / 3600 - a, 0.0)
end = np.minimum((t_last - m.YEAR_START).total_seconds() / 3600 + b, m.YEAR_HOURS)
dur = end - start
h2t = lambda h: m.YEAR_START + pd.to_timedelta(h, unit="h")
q = lambda x: np.percentile(x, [2.5, 50, 97.5])
bracket_h = case["hours_bracket"][i]
q50 = sf["q50"]; pod_at = lambda plat: m.NULL_POD_MAX / (1 + (q50[plat] / e.rate) ** m.NULL_POD_K)

print(f"event {i}: rate {e.rate:.1f} ± {e.uncertainties:.1f} kg/h (mean of {len(det)} plumes); detections "
      f"{t_first} – {t_last}; bracket {e.startTime} – {e.endTime}, clipped {bracket_h:.1f} h")
print("POD of each null at this rate:", {p: round(pod_at(p), 2) for p in sorted(set(nul.platform))})
print("sampled duration h [2.5, 50, 97.5]:", q(dur).round(1), "onset:", [str(h2t(x))[:10] for x in q(start)],
      "cessation:", [str(h2t(x))[:10] for x in q(end)])
print("P(first succeeding null on 12 Feb holds):", round(float(pod_at("EMIT (ISS, satellite)")), 2))

fig, ax = plt.subplots(figsize=(11, 4.2))
lo_s, md_s, hi_s = q(start); lo_e, md_e, hi_e = q(end)
ax.axvspan(h2t(0), pd.Timestamp(e.endTime), color="0.85", alpha=0.6, label=f"Bracket (previous rule): {bracket_h:,.0f} h in 2024")
ax.axvspan(h2t(md_s), h2t(md_e), color="tab:green", alpha=0.25,
           label=f"Sampled duration, median {np.median(dur):,.0f} h (95%: {q(dur)[0]:,.0f}–{q(dur)[2]:,.0f} h)")
ax.hlines(e.rate, h2t(lo_s), h2t(hi_e), color="tab:green", lw=1, ls=":", label="95% range of sampled onset and cessation")
ax.plot([h2t(hi_e)] * 2, [e.rate * 0.9, e.rate * 1.1], color="tab:green", lw=1)
ax.errorbar(det.observation_time, det.rate, yerr=det.rate_uncertainty, fmt="s", color="red", ms=8, capsize=4,
            label="EMIT detections (merged into one PRE)")
ax.hlines(e.rate, t_first, t_last, color="red", lw=2)
ax.plot([t_first], [e.rate], alpha=0)
ax.text(t_last + pd.Timedelta(days=3), e.rate * 1.04, f"event rate {e.rate:,.0f} ± {e.uncertainties:,.0f} kg/h", color="red", fontsize=8)
mk = {"EMIT (ISS, satellite)": "s", "Tanager-1 (satellite)": "D", "GAO (airborne)": "^"}
for plat, g in nul.groupby("platform"):
    ax.scatter(g.observation_time, np.zeros(len(g)) + 120, marker=mk.get(plat, "o"), s=55, color="gold", edgecolor="k",
               zorder=3, label=f"Null detection, {plat.split(' (')[0]} (POD at this rate {pod_at(plat):.2f})")
ax.set_ylim(0, 3200); ax.set_xlim(pd.Timestamp("2024-01-01"), pd.Timestamp("2025-01-01"))
ax.xaxis.set_major_formatter(mdates.DateFormatter("%b")); ax.set_ylabel("Emission rate (kg/h)")
ax.legend(fontsize=7.5, loc="upper right", ncol=1, framealpha=0.9)
fig.tight_layout(); fig.savefig(os.path.join(OUT, "FigureS9_event_example.png"), dpi=200)
print("wrote", os.path.join(OUT, "FigureS9_event_example.png"))
