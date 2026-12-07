"""
Type 1 (below-MDL) leaking-component model (v1.0.3, reviewer round 2, main comment 1).

* With n_inventory / leak_frequency, the site rate of a hypothetical event is the SUM of
  Binomial(n_inventory, leak_frequency) component-scale draws, so its mean is n * p * E[q].
* The component model is reset on every call: a count passed to one call never leaks into the next.
* Without an inventory the v1.0 generic prior is used and a warning is raised.
"""
import os
import sys
import warnings

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import simulations  # noqa: E402
from simulations import simulate_below_mdl  # noqa: E402

T0 = pd.Timestamp("2024-01-01")


def _events():
    return pd.DataFrame([{"source": "A", "quantity": 1.0, "duration": 10.0,
                          "start_time": T0.strftime("%Y-%m-%d %H:%M:%S"),
                          "end_time": (T0 + pd.Timedelta(hours=10)).strftime("%Y-%m-%d %H:%M:%S")}])


KW = dict(technology="define_technology", mdl_define=1.0, pod_define=0.9, pod_model="flat")


def test_inventory_mode_mean_is_n_p_mean_rate_times_miss_fraction():
    # constant component rate 1 kg/h, N ~ Binomial(200, 0.05) -> mean site rate 10 kg/h;
    # flat POD 0.9 -> expected missed mass = 0.1 * 10 kg/h * gap hours (gap = 1,000 h - 10 h event)
    t1 = T0 + pd.Timedelta(hours=1000)
    np.random.seed(1)
    r = simulate_below_mdl(_events(), T0, t1, mc_iterations=400, leak_data=[1.0],
                           n_inventory=200, leak_frequency=0.05, **KW)
    expected = 0.1 * 10.0 * 990
    assert r[6] == pytest.approx(expected, rel=0.10)
    assert simulations._sum_components is True


def test_inventory_mode_allows_zero_leaking_components():
    simulations._load_leak_data(leak_data=[1.0], n_inventory=10, leak_frequency=0.01)
    assert (simulations._num_comps == 0).mean() > 0.8
    assert simulations._component_rate(simulations._leaks_dist, np.array([0]), True) == 0.0


def test_component_model_does_not_carry_over_between_calls():
    simulations._load_leak_data(leak_data=[1.0], num_components=np.full(10, 7.0))
    assert simulations._sum_components is False and simulations._num_comps.max() == 7
    with pytest.warns(UserWarning, match="generic"):
        simulations._load_leak_data()
    assert simulations._num_comps.mean() > 2000        # v1.0 generic prior, not the previous count of 7
    simulations._load_leak_data(n_inventory=300, leak_frequency=0.02)
    assert simulations._sum_components is True and simulations._num_comps.mean() == pytest.approx(6, rel=0.1)


def test_leak_frequency_is_required_with_inventory():
    with pytest.raises(ValueError):
        simulations._load_leak_data(n_inventory=100)
    with pytest.raises(ValueError):
        simulations._load_leak_data(n_inventory=100, leak_frequency=0.0)


def test_explicit_inventory_raises_no_warning():
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        simulations._load_leak_data(n_inventory=100, leak_frequency=0.02)
