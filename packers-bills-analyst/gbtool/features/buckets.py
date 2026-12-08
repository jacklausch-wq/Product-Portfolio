"""Shared, deterministic situation buckets and play-family definitions."""

from __future__ import annotations

import numpy as np
import pandas as pd

FAMILIES = ("pass_short", "pass_medium", "pass_deep", "run_inside", "run_edge")
PASS_FAMILIES = FAMILIES[:3]
RUN_FAMILIES = FAMILIES[3:]
HIERARCHY = (
    ("down", "dist", "zone", "score", "clock"),
    ("down", "dist", "zone", "score"),
    ("down", "dist", "zone"),
    ("down", "dist"),
    ("down",),
    (),
)
LEVEL_NAMES = (
    "down-distance-zone-score-clock",
    "down-distance-zone-score",
    "down-distance-zone",
    "down-distance",
    "down",
    "league",
)


def distance_bucket(y):
    x = pd.to_numeric(y, errors="coerce")
    if np.isscalar(x):
        return ("short" if x <= 3 else "medium" if x <= 6 else "long" if x <= 10 else "very_long", False)
    return pd.Series(
        np.select([x <= 3, x <= 6, x <= 10], ["short", "medium", "long"], default="very_long"), index=x.index
    ), x.isna()


def zone_bucket(y):
    x = pd.to_numeric(y, errors="coerce")
    if np.isscalar(x):
        return (
            "backed_up"
            if x >= 90
            else "own_side"
            if x > 50
            else "opp_side"
            if x > 20
            else "red_zone"
            if x > 10
            else "goal_line",
            False,
        )
    return pd.Series(
        np.select(
            [x >= 90, x > 50, x > 20, x > 10], ["backed_up", "own_side", "opp_side", "red_zone"], default="goal_line"
        ),
        index=x.index,
    ), x.isna()


def score_bucket(d):
    x = pd.to_numeric(d, errors="coerce")
    if np.isscalar(x):
        return (
            "trail_big" if x <= -9 else "trail" if x < 0 else "tied" if x == 0 else "lead" if x <= 8 else "lead_big",
            False,
        )
    return pd.Series(
        np.select([x <= -9, x < 0, x == 0, x <= 8], ["trail_big", "trail", "tied", "lead"], default="lead_big"),
        index=x.index,
    ), x.isna()


def clock_bucket(qtr, game_seconds_remaining, half_seconds_remaining, late_q4_seconds=300, end_of_half_seconds=120):
    q, g, h = qtr, game_seconds_remaining, half_seconds_remaining
    if np.isscalar(q):
        return (
            "end_of_half"
            if q in (2, 4) and h <= end_of_half_seconds
            else "late_Q4"
            if q == 4 and g <= late_q4_seconds
            else "normal",
            False,
        )
    at_half = q.isin([2, 4]) & (h <= end_of_half_seconds)
    return pd.Series(
        np.select([at_half, (q == 4) & (g <= late_q4_seconds)], ["end_of_half", "late_Q4"], default="normal"),
        index=q.index,
    ), q.isna() | g.isna() | h.isna()


def bucket_state(
    down,
    ydstogo,
    yardline_100,
    score_differential,
    qtr,
    game_seconds_remaining,
    half_seconds_remaining,
    late_q4_seconds=300,
    end_of_half_seconds=120,
):
    def one(x):
        return x.iloc[0] if isinstance(x, pd.Series) else x

    d = int(down)
    dist = distance_bucket(ydstogo)[0]
    zone = zone_bucket(yardline_100)[0]
    score = score_bucket(score_differential)[0]
    clock = clock_bucket(qtr, game_seconds_remaining, half_seconds_remaining, late_q4_seconds, end_of_half_seconds)[0]
    return {"down": d, "dist": one(dist), "zone": one(zone), "score": one(score), "clock": one(clock)}


def assign_family(df: pd.DataFrame) -> pd.Series:
    play = df.get("play_type", pd.Series(index=df.index, dtype=object)).astype(str).str.lower()
    sack_col = df["sack"] if "sack" in df else pd.Series(0, index=df.index)
    scramble_col = df["qb_scramble"] if "qb_scramble" in df else pd.Series(0, index=df.index)
    sack = pd.to_numeric(sack_col, errors="coerce").fillna(0).astype(bool)
    scramble = pd.to_numeric(scramble_col, errors="coerce").fillna(0).astype(bool)
    air = pd.to_numeric(df.get("air_yards", np.nan), errors="coerce")
    run_gap = df.get("run_gap", pd.Series(index=df.index, dtype=object)).astype(str).str.lower()
    run_loc = df.get("run_location", pd.Series(index=df.index, dtype=object)).astype(str).str.lower()
    fam = pd.Series(index=df.index, dtype=object)
    is_pass = play.eq("pass") & ~sack & ~scramble
    fam.loc[is_pass & (air < 10)] = "pass_short"
    fam.loc[is_pass & air.between(10, 19, inclusive="both")] = "pass_medium"
    fam.loc[is_pass & (air >= 20)] = "pass_deep"
    is_run = play.eq("run") & ~scramble
    edge = run_gap.isin(["end", "tackle", "edge"]) | run_loc.isin(["left", "right", "outside"])
    inside = run_gap.isin(["guard", "center", "middle"]) | run_loc.eq("middle")
    fam.loc[is_run & edge] = "run_edge"
    fam.loc[is_run & inside & ~edge] = "run_inside"
    return fam


def play_filter_mask(df: pd.DataFrame, garbage_time: dict | None = None) -> pd.Series:
    m = df.get("play_type", pd.Series(index=df.index, dtype=object)).isin(["pass", "run"])
    for col in ("qb_kneel", "qb_spike", "two_point_attempt", "play_deleted"):
        if col in df:
            m &= ~pd.to_numeric(df[col], errors="coerce").fillna(0).astype(bool)
    if garbage_time and garbage_time.get("enabled") and "wp" in df:
        wp = pd.to_numeric(df.wp, errors="coerce")
        m &= wp.isna() | ((wp >= garbage_time.get("wp_low", 0.05)) & (wp <= garbage_time.get("wp_high", 0.95)))
    return m
