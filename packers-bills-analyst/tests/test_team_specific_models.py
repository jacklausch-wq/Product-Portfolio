import pandas as pd

from gbtool.engine.would import WouldModel
from gbtool.engine.profiles import Overhead
from gbtool.features.buckets import FAMILIES


def _would_frame(team, family, n):
    rows = []
    for i in range(n):
        rows.append({
            "posteam": team, "season": 2025, "family": family, "w_off": 1.0,
            "down": 1, "dist": "short", "zone": "own_side", "score": "tied", "clock": "normal",
        })
    return rows


def test_would_uses_team_history_without_league_prior():
    rows = _would_frame("GB", "run_inside", 30) + _would_frame("BUF", "pass_short", 300)
    cfg = {"would": {"k": 10, "min_n_league": 1}}
    model = WouldModel(pd.DataFrame(rows), cfg)
    state = pd.DataFrame([{
        "posteam": "GB", "down": 1, "dist": "short", "zone": "own_side", "score": "tied", "clock": "normal",
    }])

    probs = model.predict_frame(state)[0]

    assert FAMILIES[probs.argmax()] == "run_inside"
    assert probs[FAMILIES.index("run_inside")] > 0.99


def test_overhead_uses_offense_and_defense_team_dropback_history():
    rows = []
    for _ in range(10):
        rows.append({"posteam": "GB", "defteam": "BUF", "down": 1, "dist": "medium",
                     "is_sack": 1.0, "is_scramble": 0.0, "epa": -1.0, "wpa": -0.02})
    for _ in range(10):
        rows.append({"posteam": "CHI", "defteam": "DET", "down": 1, "dist": "medium",
                     "is_sack": 0.0, "is_scramble": 0.0, "epa": 0.2, "wpa": 0.01})
    dropbacks = pd.DataFrame(rows)
    # The test asserts the team-cell aggregation API exists and does not rely on league aggregates.
    overhead = Overhead(dropbacks, min_n=2)
    result = overhead.get({"down": 1, "dist": "medium"}, "GB", "BUF")
    assert result["sack_rate"] == 1.0
