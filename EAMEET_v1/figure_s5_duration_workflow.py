"""
Figure S5 (round-2 main comment 4): workflow of the detection-conditioned PRE duration simulation as implemented
(simulations.sample_conditional_duration; case study/cs1_joint_ensemble.sample_event_hours). Replaces the former
flowchart of the per-time-step binomial routine.
Output: ../docs/figures/FigureS5_duration_workflow.png
"""
import os
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(os.path.dirname(HERE), "docs", "figures"); os.makedirs(OUT, exist_ok=True)

BOXES = [  # (key, x, y, w, h, text, colour)
    ("in", 0.5, 0.93, 0.86, 0.09,
     "Inputs for one PRE: detection span [t_first, t_last]; preceding null detections (nearest first) and succeeding\n"
     "null detections, each with the technology that produced it; event rate Q; leak-production rate LPR;\n"
     "null-repair rate NRR (Fox et al., 2021); fall-back bounds (neighbouring event of the same source, or the\n"
     "start / end of the reporting period or the user-specified cap)", "#e8eef7"),
    ("haz", 0.5, 0.80, 0.86, 0.065,
     "Hourly hazards: λ_on from LPR, λ_off from NRR (per operator visit, rate-dependent through p_max)",
     "#e8eef7"),
    ("loop", 0.5, 0.705, 0.5, 0.05, "Repeat for each Monte Carlo iteration k = 1 … N", "#fff4d6"),
    ("pnd", 0.25, 0.585, 0.44, 0.115,
     "Preceding bound t_PND\nWalk the preceding null detections outward;\naccept each with POD_tech(Q) of the technology\n"
     "that produced it; t_PND = first accepted,\nelse the fall-back bound", "#eaf5ea"),
    ("snd", 0.75, 0.585, 0.44, 0.115,
     "Succeeding bound t_SND\nWalk the succeeding null detections outward;\naccept each with POD_tech(Q);\n"
     "t_SND = first accepted, else the fall-back\nbound (cap)", "#eaf5ea"),
    ("a", 0.25, 0.425, 0.44, 0.1,
     "Onset extension a\na ~ exponential with rate λ_off − λ_on,\ntruncated to [0, t_first − t_PND]",
     "#eaf5ea"),
    ("b", 0.75, 0.425, 0.44, 0.1,
     "Cessation extension b\nb ~ exponential with rate λ_off,\ntruncated to [0, t_SND − t_last]", "#eaf5ea"),
    ("d", 0.5, 0.29, 0.86, 0.075,
     "t_start = t_first − a,  t_end = t_last + b,  D^(k) = a + (t_last − t_first) + b\n"
     "(the duration always contains the detection span; clipped to the reporting period)", "#eaf5ea"),
    ("out1", 0.25, 0.135, 0.44, 0.115,
     "Single-site pipeline (annualize_snapshot)\nmedian of D^(k) = PRE duration;\n2.5th / 97.5th percentiles = its\n"
     "uncertainty interval (Eqs. 5, 7, 8)", "#f7e8ee"),
    ("out2", 0.75, 0.135, 0.44, 0.115,
     "Joint Monte Carlo ensemble (Eqs. 10–13)\none draw D^(k) per iteration enters the PRE\nterm and the UE "
     "refit of the same iteration\n(Case Studies 1 and 2)", "#f7e8ee"),
]

fig, ax = plt.subplots(figsize=(9.5, 10.5)); ax.set_xlim(0, 1.07); ax.set_ylim(0.05, 1.0); ax.axis("off")
pos = {}
for k, x, y, w, h, txt, col in BOXES:
    ax.add_patch(FancyBboxPatch((x - w / 2, y - h / 2), w, h, boxstyle="round,pad=0.008", fc=col, ec="0.3", lw=1))
    ax.text(x, y, txt, ha="center", va="center", fontsize=8.6, wrap=True)
    pos[k] = (x, y, w, h)


def arrow(k1, k2, dx1=0.0, dx2=0.0):
    x1, y1, _, h1 = pos[k1]; x2, y2, _, h2 = pos[k2]
    ax.annotate("", xy=(x2 + dx2, y2 + h2 / 2 + 0.004), xytext=(x1 + dx1, y1 - h1 / 2 - 0.004),
                arrowprops=dict(arrowstyle="-|>", color="0.25", lw=1.1))


arrow("in", "haz"); arrow("haz", "loop")
arrow("loop", "pnd", dx1=-0.12); arrow("loop", "snd", dx1=0.12)
arrow("pnd", "a"); arrow("snd", "b"); arrow("a", "d", dx2=-0.25); arrow("b", "d", dx2=0.25)
arrow("d", "out1", dx1=-0.25); arrow("d", "out2", dx1=0.25)
# loop-back arrow
ax.plot([0.935, 1.02, 1.02], [0.29, 0.29, 0.705], color="0.45", lw=1, ls="--")
ax.annotate("", xy=(0.755, 0.705), xytext=(1.02, 0.705), arrowprops=dict(arrowstyle="-|>", color="0.45", lw=1, ls="--"))
ax.text(1.035, 0.50, "next k", rotation=90, va="center", fontsize=8, color="0.35")
fig.tight_layout()
for ext, kw in (("png", {"dpi": 600}), ("tiff", {"dpi": 600}), ("pdf", {}), ("svg", {})):
    p = os.path.join(OUT, f"FigureS5_duration_workflow.{ext}")
    fig.savefig(p, bbox_inches="tight", **kw)
    print("wrote", p)
