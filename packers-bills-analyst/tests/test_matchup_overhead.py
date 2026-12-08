import numpy as np

from gbtool.engine.matchup import FamilyEstimate, apply_overhead


def test_zero_rate_missing_scramble_value_does_not_make_pass_estimate_nan():
    estimate = FamilyEstimate(
        family="pass_short",
        level=5,
        level_name="down",
        low_confidence=True,
        n_eff_off=10,
        n_eff_def=10,
        league_n=1000,
        point={"epa": 0.1},
        draws={},
    )
    overhead = {
        "sack_rate": 0.05,
        "scramble_rate": 0.0,
        "epa_sack": -1.0,
        "epa_scramble": np.nan,
    }
    value, _ = apply_overhead(estimate, overhead, "epa")
    assert np.isfinite(value)
    assert value == 0.045
