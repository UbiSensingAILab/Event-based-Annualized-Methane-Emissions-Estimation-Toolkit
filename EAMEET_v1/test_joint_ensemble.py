"""
Joint Monte Carlo ensemble of a CMS-monitored site (v1.0.3, reviewer round 2, main comment 2).
"""
import os
import sys

import numpy as np
import pytest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from annualize import cms_joint_ensemble, rel_unc_to_sigma  # noqa: E402

N = 40
RATE = np.full(N, 10.0)
DUR = np.full(N, 5.0)
KW = dict(rel_u=np.full(N, 0.4), is_re=np.zeros(N, bool), cms_dur_mask=np.ones(N, bool),
          classes=np.full(N, "A"), mon_h=1000.0, n_iter=4000, seed=1)


def test_no_error_no_unmonitored_period_returns_measured_mass():
    kw = {**KW, "rel_u": np.zeros(N), "cms_dur_mask": np.zeros(N, bool)}
    r = cms_joint_ensemble(RATE, DUR, unmon_h=0.0, **kw)
    assert np.allclose(r["total"], RATE @ DUR)


def test_errors_are_mean_preserving():
    r = cms_joint_ensemble(RATE, DUR, unmon_h=0.0, **KW)
    assert r["measured"].mean() == pytest.approx(RATE @ DUR, rel=0.01)


def test_shared_cms_error_widens_the_measured_interval():
    s0 = cms_joint_ensemble(RATE, DUR, unmon_h=0.0, rho=0.0, shared_group=np.full(N, "CMS"), **KW)["summary"]["measured"]
    s1 = cms_joint_ensemble(RATE, DUR, unmon_h=0.0, rho=1.0, shared_group=np.full(N, "CMS"), **KW)["summary"]["measured"]
    assert (s1["hi"] - s1["lo"]) > 3 * (s0["hi"] - s0["lo"])


def test_halfwidth_convention_is_narrower_than_sd():
    assert rel_unc_to_sigma(0.4, "halfwidth95") < rel_unc_to_sigma(0.4, "sd")
    assert rel_unc_to_sigma(0.4, "sd") == pytest.approx(np.sqrt(np.log(1.16)))
    with pytest.raises(ValueError):
        rel_unc_to_sigma(0.4, "2sigma")


def test_unresolved_term_depends_on_the_sampled_measured_events():
    # one long event whose duration is uncertain: a longer sampled duration means more measured mass AND a
    # higher occupancy for the extrapolation, so the two terms are positively correlated within the ensemble
    rate, dur = np.array([10.0]), np.array([200.0])
    r = cms_joint_ensemble(rate, dur, rel_u=[0.0], is_re=[False], cms_dur_mask=[False], classes=["A"],
                           mon_h=1000.0, unmon_h=1000.0, n_iter=3000, seed=2,
                           dur_samples={0: np.linspace(50, 400, 200)}, bootstrap=False)
    assert np.corrcoef(r["measured"], r["ue2_detected"])[0, 1] > 0.3


def test_horvitz_thompson_term_expectation():
    # flat POD 0.5 above an MDL of 1: each event stands for (1 - p) / p = 1 missed event of equal mass
    kw = {**KW, "rel_u": np.zeros(N), "cms_dur_mask": np.zeros(N, bool)}
    r = cms_joint_ensemble(RATE, DUR, unmon_h=0.0, pod_fn=lambda q: np.full(np.size(q), 0.5), mdl=1.0, **kw)
    assert r["ue1b"].mean() == pytest.approx(RATE @ DUR, rel=0.05)


def test_class_monitored_hours_scale_the_extrapolation():
    # v1.0.4 (reviewer round 3, comment 2): a class observed for half of the monitored period has twice the
    # occupancy, and its own unmonitored hours are extrapolated; other classes keep mon_h / unmon_h
    kw = dict(rel_u=np.zeros(2 * N), is_re=np.zeros(2 * N, bool), cms_dur_mask=np.zeros(2 * N, bool),
              classes=np.r_[np.full(N, "A"), np.full(N, "B")], mon_h=1000.0, unmon_h=1000.0, n_iter=3000, seed=3,
              bootstrap=False)
    rate, dur = np.r_[RATE, RATE], np.r_[DUR, DUR]
    base = cms_joint_ensemble(rate, dur, **kw)["ue2_detected"].mean()
    half = cms_joint_ensemble(rate, dur, class_mon_h={"A": 500.0}, class_unmon_h={"A": 1500.0}, **kw)["ue2_detected"].mean()
    mass = RATE @ DUR                       # per class: occupancy 0.2 over 1000 h -> the measured mass again
    assert base == pytest.approx(2 * mass, rel=0.05)
    assert half == pytest.approx(mass + 3 * mass, rel=0.05)   # A: occupancy 0.4 over 1500 h
    with pytest.raises(ValueError):
        cms_joint_ensemble(rate, dur, class_mon_h={"A": 500.0}, type2="pooled", **kw)


def test_type1_rate_is_carried_over_its_own_hours():
    kw = {**KW, "rel_u": np.zeros(N), "cms_dur_mask": np.zeros(N, bool), "n_iter": 50}
    r = cms_joint_ensemble(RATE, DUR, unmon_h=1000.0, ue1a_draws=np.full(50, 100.0), type1_mon_h=500.0,
                           type1_unmon_h=1500.0, **kw)
    assert np.allclose(r["ue2_undetected"], 300.0)
