import pandas as pd

from gbtool.engine.defense_style import add_pregame_defense_style


def test_defensive_style_features_use_only_prior_games():
    plays = pd.DataFrame(
        [
            {"game_id": "g1", "play_id": i, "game_date": "2025-09-01", "defteam": "BUF", "play_type": kind}
            for i, kind in enumerate(["pass", "pass", "pass", "pass", "run", "run", "run", "run"], 1)
        ]
        + [
            {"game_id": "g2", "play_id": 20, "game_date": "2025-09-08", "defteam": "BUF", "play_type": "pass"}
        ]
    )
    ftn = pd.DataFrame(
        [
            {"nflverse_game_id": "g1", "nflverse_play_id": i, "n_blitzers": blitz, "n_defense_box": box,
             "n_pass_rushers": rush}
            for i, (blitz, box, rush) in enumerate(
                [(0, 6, 4), (2, 7, 5), (0, 6, 4), (1, 7, 5),
                 (0, 8, 0), (0, 7, 0), (0, 6, 0), (0, 8, 0)], 1
            )
        ]
        + [{"nflverse_game_id": "g2", "nflverse_play_id": 20, "n_blitzers": 99,
            "n_defense_box": 11, "n_pass_rushers": 99}]
    )

    enriched = add_pregame_defense_style(plays, ftn)
    g1 = enriched[enriched.game_id == "g1"]
    g2 = enriched[enriched.game_id == "g2"].iloc[0]

    assert (g1["def_style_prior_games"] == 0).all()
    assert g2["def_blitz_rate"] == 0.5
    assert g2["def_heavy_box_rate"] == 0.75
    assert g2["def_mean_pass_rushers"] == 4.5
    assert g2["def_style_prior_plays"] == 8


def test_unknown_charting_features_fall_back_to_neutral_zero():
    plays = pd.DataFrame(
        [{"game_id": "g1", "play_id": 1, "game_date": "2025-09-01", "defteam": "BUF", "play_type": "pass"}]
    )
    enriched = add_pregame_defense_style(plays, pd.DataFrame())
    row = enriched.iloc[0]
    assert row["def_blitz_rate"] == 0
    assert row["def_heavy_box_rate"] == 0
    assert row["def_mean_pass_rushers"] == 0
    assert row["def_style_prior_plays"] == 0
