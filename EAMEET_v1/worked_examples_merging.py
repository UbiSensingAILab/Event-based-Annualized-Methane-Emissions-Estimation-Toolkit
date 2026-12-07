"""
Worked examples of the time-weighted, scale-aware combination of observations within an event
(SI Section S2.2; reviewer comment 5 and round-2 main comment 4). Prints the sub-interval table of each example and the
resulting event rate, duration and quantity, demonstrates invariance to merge order, duplication and record splitting
through the full converter (convert_to_emission_event_model), and writes validation_outputs/worked_examples_merging.md,
worked_examples_subintervals.csv and worked_examples_invariance.csv.
Run: python worked_examples_merging.py
"""
import os, sys
import pandas as pd
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from emission_event_converter import convert_to_emission_event_model, integrate_event

MAPPING = {"id": "id", "rate": "rate", "source": "source", "uncertainties": "unc", "start_time": "start",
           "end_time": "end", "time": "time", "observation_type": "obs_type", "observation_scale": "scale", "feature": "feature"}
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "validation_outputs"); os.makedirs(OUT, exist_ok=True)


def df(rows):
    return pd.DataFrame([dict(id=i, source="Site", time=t, start=s, end=e, rate=r, unc=u, obs_type=k, scale=sc, feature=f)
                         for i, t, s, e, r, u, k, sc, f in rows])


EXAMPLES = {
    "Example 1 - repeatedly observed persistent leak (two overlapping CMS alarms on one compressor)": [
        ("CMS-a", "2024-03-01 00:00", "2024-03-01 00:00", "2024-03-01 10:00", 10.0, 2.0, "cms", "equipment", "Compressor-1"),
        ("CMS-b", "2024-03-01 08:00", "2024-03-01 08:00", "2024-03-01 20:00", 20.0, 4.0, "cms", "equipment", "Compressor-1")],
    "Example 2 - concurrent emissions from two components (OGI-quantified, overlapping intervals)": [
        ("OGI-1", "2024-03-01 00:00", "2024-03-01 00:00", "2024-03-01 10:00", 2.0, 0.5, "ogi", "component", "Valve-1"),
        ("OGI-2", "2024-03-01 00:00", "2024-03-01 04:00", "2024-03-01 10:00", 3.0, 0.6, "ogi", "component", "Flange-7")],
    "Example 3 - facility measurement overlapping component measurements": [
        ("FLY-1", "2024-03-01 05:00", "2024-03-01 02:00", "2024-03-01 08:00", 12.0, 3.0, "flyover", "site", "Site"),
        ("OGI-1", "2024-03-01 00:00", "2024-03-01 00:00", "2024-03-01 10:00", 2.0, 0.5, "ogi", "component", "Valve-1"),
        ("OGI-2", "2024-03-01 00:00", "2024-03-01 04:00", "2024-03-01 10:00", 3.0, 0.6, "ogi", "component", "Flange-7")],
    "Example 4 - duplicate record and split record (Example 1 with CMS-b duplicated and CMS-a split at 06:00)": [
        ("CMS-a1", "2024-03-01 00:00", "2024-03-01 00:00", "2024-03-01 06:00", 10.0, 2.0, "cms", "equipment", "Compressor-1"),
        ("CMS-a2", "2024-03-01 06:00", "2024-03-01 06:00", "2024-03-01 10:00", 10.0, 2.0, "cms", "equipment", "Compressor-1"),
        ("CMS-b", "2024-03-01 08:00", "2024-03-01 08:00", "2024-03-01 20:00", 20.0, 4.0, "cms", "equipment", "Compressor-1"),
        ("CMS-b-dup", "2024-03-01 08:00", "2024-03-01 08:00", "2024-03-01 20:00", 20.0, 4.0, "cms", "equipment", "Compressor-1")],
}

lines, sub_rows = [], []
for title, rows in EXAMPLES.items():
    ev = convert_to_emission_event_model(df(rows), MAPPING, time_column="time", emission_characteristics="intermittent")
    obs = [dict(id=i, rate=r, uncertainty=u, observation_type=k, scale=sc, feature=f, start=s, end=e) for i, t, s, e, r, u, k, sc, f in rows]
    integ = integrate_event(obs, ev.startTime.iloc[0], ev.endTime.iloc[0])
    lines += [f"**{title}**", "", "| Observation | Scale / feature | Interval | Rate (kg/h) |", "|---|---|---|---|"]
    for i, t, s, e, r, u, k, sc, f in rows:
        lines.append(f"| {i} ({k}) | {sc} / {f} | {s[11:]}-{e[11:]} | {r:g} +/- {u:g} |")
    lines += ["", "| Sub-interval | Active observations | Rule | Rate (kg/h) | Mass (kg) |", "|---|---|---|---|---|"]
    for a, b, r, u in integ["segments"]:
        act = [o for o in obs if (o["start"] is None) or (pd.to_datetime(o["start"]) <= a and pd.to_datetime(o["end"]) >= b)]
        names = ", ".join(o["id"] for o in act)
        scales = {o["scale"] for o in act}; feats = {(o["scale"], o["feature"]) for o in act}
        if len(act) == 1: rule = "single observation"
        elif len(scales) > 1: rule = "components summed, then averaged with the site measurement"
        elif len(feats) > 1: rule = "distinct features summed"
        else: rule = "replicates averaged"
        lines.append(f"| {a:%H:%M}-{b:%H:%M} | {names} | {rule} | {r:.2f} | {r * (b - a).total_seconds() / 3600:.1f} |")
        sub_rows.append(dict(example=title.split(" - ")[0], subinterval=f"{a:%H:%M}-{b:%H:%M}", active=names, rule=rule,
                             rate=r, uncertainty=u, mass=r * (b - a).total_seconds() / 3600,
                             event_rate=integ["rate"], event_unc=integ["uncertainty"], event_quantity=integ["quantity"],
                             event_duration=integ["duration"], former_rate=sum(x[4] for x in rows) / len(rows)))
    naive = sum(r for *_, r, u, k, sc, f in rows) / len(rows)
    lines += ["", f"Event: duration {integ['duration']:.0f} h, quantity {integ['quantity']:.1f} kg, resolved rate {integ['rate']:.2f} kg/h "
              f"(uncertainty {integ['uncertainty']:.2f} kg/h). Former rule (mean of the observed rates x union): "
              f"{naive:.2f} kg/h x {integ['duration']:.0f} h = {naive * integ['duration']:.1f} kg.", ""]
    print(lines[-2])
# ---- invariance through the full converter: merge order, duplicate records, a record split into consecutive pieces
BASE = EXAMPLES["Example 1 - repeatedly observed persistent leak (two overlapping CMS alarms on one compressor)"]
SPLIT = [("CMS-a1", "2024-03-01 00:00", "2024-03-01 00:00", "2024-03-01 06:00", 10.0, 2.0, "cms", "equipment", "Compressor-1"),
         ("CMS-a2", "2024-03-01 06:00", "2024-03-01 06:00", "2024-03-01 10:00", 10.0, 2.0, "cms", "equipment", "Compressor-1")]
DUP = [("CMS-b-dup", "2024-03-01 08:00", "2024-03-01 08:00", "2024-03-01 20:00", 20.0, 4.0, "cms", "equipment", "Compressor-1")]
EX3 = EXAMPLES["Example 3 - facility measurement overlapping component measurements"]
VARIANTS = [
    ("Example 1 as recorded (CMS-a, CMS-b)", BASE),
    ("Merge order reversed (CMS-b, CMS-a)", BASE[::-1]),
    ("CMS-b recorded twice (duplicate record)", BASE + DUP),
    ("CMS-a split at 06:00 into two consecutive records", SPLIT + BASE[1:]),
    ("Split, duplicated and reversed together", (SPLIT + BASE[1:] + DUP)[::-1]),
    ("Example 3 as recorded (FLY-1, OGI-1, OGI-2)", EX3),
    ("Example 3, all six merge orders", None),
]
import itertools
inv = []
for name, rows in VARIANTS:
    if rows is None:
        res = []
        for perm in itertools.permutations(EX3):
            ev = convert_to_emission_event_model(df(list(perm)), MAPPING, time_column="time", emission_characteristics="intermittent")
            res.append((len(ev), ev.duration.iloc[0], ev.quantity.iloc[0], ev.rate.iloc[0], ev.uncertainties.iloc[0]))
        assert len(set((n, round(d, 9), round(q, 9), round(r, 9), round(u, 9)) for n, d, q, r, u in res)) == 1, res
        n, d_, q, r, u = res[0]
    else:
        ev = convert_to_emission_event_model(df(rows), MAPPING, time_column="time", emission_characteristics="intermittent")
        n, d_, q, r, u = len(ev), ev.duration.iloc[0], ev.quantity.iloc[0], ev.rate.iloc[0], ev.uncertainties.iloc[0]
    inv.append(dict(variant=name, n_records=len(EX3) if rows is None else len(rows), n_events=n, duration_h=d_, quantity_kg=q,
                    rate_kg_h=r, uncertainty_kg_h=u))
inv = pd.DataFrame(inv)
lines += ["**Invariance through the full converter (convert_to_emission_event_model)**", "",
          "| Variant | Records | Events | Duration (h) | Quantity (kg) | Rate (kg/h) | Uncertainty (kg/h) |", "|---|---|---|---|---|---|---|"]
for _, v in inv.iterrows():
    lines.append(f"| {v.variant} | {v.n_records} | {v.n_events} | {v.duration_h:.1f} | {v.quantity_kg:.1f} | {v.rate_kg_h:.2f} | {v.uncertainty_kg_h:.2f} |")
print(inv.round(3).to_string(index=False))
inv.to_csv(os.path.join(OUT, "worked_examples_invariance.csv"), index=False)
pd.DataFrame(sub_rows).to_csv(os.path.join(OUT, "worked_examples_subintervals.csv"), index=False)
open(os.path.join(OUT, "worked_examples_merging.md"), "w").write("\n".join(lines))
print("wrote validation_outputs/worked_examples_merging.md")
