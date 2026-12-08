"""Canonical nflverse PBP preparation. Betting-derived fields are excluded at ingestion and here."""

from __future__ import annotations

import pandas as pd

from gbtool.features.buckets import (
    assign_family,
    distance_bucket,
    play_filter_mask,
    score_bucket,
    zone_bucket,
    clock_bucket,
)
from gbtool.ingest.nflverse import drop_betting_columns

REQUIRED_COLUMNS = [
    "down",
    "ydstogo",
    "yardline_100",
    "game_seconds_remaining",
    "half_seconds_remaining",
    "qtr",
    "score_differential",
    "posteam",
    "defteam",
    "play_type",
    "yards_gained",
    "epa",
    "wpa",
    "success",
    "game_id",
    "game_date",
    "season",
    "week",
]


def prepare_plays(pbp: pd.DataFrame, cfg: dict) -> tuple[pd.DataFrame, pd.DataFrame]:
    df = drop_betting_columns(pbp.copy())
    missing = [c for c in REQUIRED_COLUMNS if c not in df]
    if missing:
        raise ValueError(f"nflverse play-by-play is missing required columns: {missing}")
    for c in ("epa", "wpa", "success", "yards_gained", "interception", "fumble_lost", "sack", "qb_scramble", "wp"):
        if c not in df:
            df[c] = 0.0
    df["game_date"] = pd.to_datetime(df.game_date, errors="coerce")
    df["family"] = assign_family(df)
    base = play_filter_mask(df, cfg["plays"].get("garbage_time")) & df.family.notna()
    df["dist"], _ = distance_bucket(df.ydstogo)
    df["zone"], _ = zone_bucket(df.yardline_100)
    df["score"], _ = score_bucket(df.score_differential)
    df["clock"], _ = clock_bucket(
        df.qtr,
        df.game_seconds_remaining,
        df.half_seconds_remaining,
        cfg["thresholds"]["late_q4_seconds"],
        cfg["thresholds"]["end_of_half_seconds"],
    )
    p = df.loc[base].copy()
    p["explosive"] = (
        (p.family.str.startswith("pass") & (p.yards_gained >= cfg["plays"]["explosive_pass_yards"]))
        | (p.family.str.startswith("run") & (p.yards_gained >= cfg["plays"]["explosive_run_yards"]))
    ).astype(float)
    for c in ("epa", "wpa", "success", "explosive", "yards_gained", "interception", "fumble_lost"):
        p[c] = pd.to_numeric(p[c], errors="coerce").fillna(0.0)
    db = df[df.play_type.eq("pass") & df.down.notna()].copy()
    db["is_sack"] = pd.to_numeric(db.sack, errors="coerce").fillna(0).astype(int)
    db["is_scramble"] = pd.to_numeric(db.qb_scramble, errors="coerce").fillna(0).astype(int)
    db["dist"], _ = distance_bucket(db.ydstogo)
    db["epa"] = pd.to_numeric(db.epa, errors="coerce").fillna(0.0)
    db["wpa"] = pd.to_numeric(db.wpa, errors="coerce").fillna(0.0)
    return p.reset_index(drop=True), db.reset_index(drop=True)
