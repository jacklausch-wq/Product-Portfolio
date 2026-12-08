import numpy as np

from gbtool.engine.matchup import FamilyEstimate, SituationEstimate
from gbtool.engine.verdict import verdict


def test_verdict_uses_top_level_spec_thresholds():
    draws = np.array([0.04, 0.05, 0.06, 0.07])
    families = {
        "run_inside": FamilyEstimate(
            "run_inside", 0, "fine", False, 50, 50, 100, {"epa": 0.1, "wpa": 0.01}, {"epa": draws, "wpa": draws / 10}
        ),
        "run_edge": FamilyEstimate(
            "run_edge",
            0,
            "fine",
            False,
            50,
            50,
            100,
            {"epa": 0.3, "wpa": 0.03},
            {"epa": draws + 0.2, "wpa": draws / 10 + 0.02},
        ),
    }
    estimate = SituationEstimate(
        {},
        families,
        {"sack_rate": 0, "scramble_rate": 0, "epa_sack": 0, "epa_scramble": 0, "wpa_sack": 0, "wpa_scramble": 0},
        4,
        {},
    )
    config = {
        "value_gap_epa": 0.05,
        "value_gap_wpa": 0.02,
        "value_gap_min_prob": 0.8,
        "bootstrap": {"interval": 0.8},
        "verdict": {},
    }
    result = verdict(
        estimate, {"probs": {"run_inside": 0.8, "run_edge": 0.2}}, {"run_inside": 0.0, "run_edge": 1.0}, "epa", config
    )
    assert result["label"] == "Value gap"
    assert result["left_on_table_per_snap"] >= 0.05
