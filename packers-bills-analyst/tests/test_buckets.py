import numpy as np
import pandas as pd
import pytest

from gbtool.features.buckets import (
    assign_family,
    bucket_state,
    clock_bucket,
    distance_bucket,
    play_filter_mask,
    score_bucket,
    zone_bucket,
)


def test_spec_example_second_and_4_on_own_39():
    # 2nd and 4 on the Packers' own 39 -> yardline_100 = 61 -> down 2, medium, own_side
    b = bucket_state(
        down=2,
        ydstogo=4,
        yardline_100=61,
        score_differential=3,
        qtr=3,
        game_seconds_remaining=1500,
        half_seconds_remaining=1500,
    )
    assert b == {"down": 2, "dist": "medium", "zone": "own_side", "score": "lead", "clock": "normal"}


@pytest.mark.parametrize(
    "y,exp",
    [
        (1, "short"),
        (3, "short"),
        (4, "medium"),
        (6, "medium"),
        (7, "long"),
        (10, "long"),
        (11, "very_long"),
        (25, "very_long"),
    ],
)
def test_distance(y, exp):
    assert distance_bucket(y)[0] == exp


@pytest.mark.parametrize(
    "y,exp",
    [
        (99, "backed_up"),
        (90, "backed_up"),
        (89, "own_side"),
        (51, "own_side"),
        (50, "opp_side"),
        (21, "opp_side"),
        (20, "red_zone"),
        (11, "red_zone"),
        (10, "goal_line"),
        (1, "goal_line"),
    ],
)
def test_zone(y, exp):
    assert zone_bucket(y)[0] == exp


@pytest.mark.parametrize(
    "d,exp",
    [
        (-14, "trail_big"),
        (-9, "trail_big"),
        (-8, "trail"),
        (-1, "trail"),
        (0, "tied"),
        (1, "lead"),
        (8, "lead"),
        (9, "lead_big"),
    ],
)
def test_score(d, exp):
    assert score_bucket(d)[0] == exp


@pytest.mark.parametrize(
    "q,gsr,hsr,exp",
    [
        (1, 2000, 2000, "normal"),
        (2, 1000, 90, "end_of_half"),
        (2, 1000, 121, "normal"),
        (4, 240, 240, "late_Q4"),
        (4, 100, 100, "end_of_half"),
        (3, 100, 100, "normal"),
        (4, 301, 301, "normal"),
    ],
)
def test_clock(q, gsr, hsr, exp):
    assert clock_bucket(q, gsr, hsr)[0] == exp


def _df(**cols):
    n = len(next(iter(cols.values())))
    base = {
        "play_type": ["pass"] * n,
        "air_yards": [np.nan] * n,
        "sack": [0] * n,
        "qb_scramble": [0] * n,
        "run_gap": [None] * n,
        "run_location": [None] * n,
    }
    base.update(cols)
    return pd.DataFrame(base)


def test_pass_families_by_air_yards():
    df = _df(air_yards=[-3, 9, 10, 19, 20, 40])
    assert list(assign_family(df)) == [
        "pass_short",
        "pass_short",
        "pass_medium",
        "pass_medium",
        "pass_deep",
        "pass_deep",
    ]


def test_sacks_and_scrambles_are_not_families():
    df = _df(air_yards=[np.nan, 5.0], sack=[1, 0], qb_scramble=[0, 1])
    assert assign_family(df).isna().all()


def test_run_families():
    df = _df(
        play_type=["run"] * 6,
        run_gap=["guard", "tackle", "end", None, None, None],
        run_location=["middle", "left", "right", "left", "middle", None],
    )
    fam = list(assign_family(df))
    assert fam[:5] == ["run_inside", "run_edge", "run_edge", "run_edge", "run_inside"]
    assert pd.isna(fam[5])


def test_play_filter_excludes_kneels_spikes_two_point():
    df = _df(
        play_type=["pass", "run", "run", "pass", "no_play"],
        qb_kneel=[0, 1, 0, 0, 0],
        qb_spike=[0, 0, 0, 1, 0],
        two_point_attempt=[0, 0, 1, 0, 0],
        wp=[0.5] * 5,
    )
    assert list(play_filter_mask(df)) == [True, False, False, False, False]


def test_garbage_time_filter():
    df = _df(play_type=["pass"] * 3, wp=[0.02, 0.5, 0.97])
    m = play_filter_mask(df, {"enabled": True, "wp_low": 0.05, "wp_high": 0.95})
    assert list(m) == [False, True, False]
