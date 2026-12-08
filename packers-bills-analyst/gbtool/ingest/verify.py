"""Verification pass (spec section 21): run BEFORE any modeling code.
Confirms which nflverse access path works, lists real column names, reports spec mismatches."""

from __future__ import annotations

import json

from gbtool.features.plays import REQUIRED_COLUMNS
from gbtool.ingest import nflverse as nv

SPEC_COLUMNS = {
    "pbp": REQUIRED_COLUMNS
    + [
        "pass_length",
        "air_yards",
        "pass_location",
        "run_location",
        "run_gap",
        "qb_dropback",
        "qb_scramble",
        "sack",
        "interception",
        "fumble_lost",
        "penalty",
        "shotgun",
        "no_huddle",
        "posteam_timeouts_remaining",
        "defteam_timeouts_remaining",
        "roof",
        "surface",
        "temp",
        "wind",
        "weather",
        "location",
        "home_team",
        "away_team",
        "xpass",
        "pass_oe",
        "qb_kneel",
        "qb_spike",
        "two_point_attempt",
    ],
    "schedules": [
        "game_id",
        "season",
        "week",
        "gameday",
        "gametime",
        "home_team",
        "away_team",
        "roof",
        "surface",
        "temp",
        "wind",
        "home_coach",
        "away_coach",
        "location",
    ],
}


def run(cfg: dict, probe_season: int | None = None) -> dict:
    report: dict = {"access_path_detected": nv.detect_access_path(), "datasets": {}}
    season = probe_season or int(cfg["season"]) - 1
    for ds in nv.DATASETS:
        entry: dict = {}
        try:
            df, src = nv.pull(ds, None if not nv.DIRECT[ds][2] else season)
            entry.update(ok=True, source=src, rows=int(len(df)), n_columns=int(df.shape[1]), columns=list(df.columns))
            want = SPEC_COLUMNS.get(ds)
            if want:
                entry["spec_columns_missing"] = [c for c in want if c not in df.columns]
            bad = [c for c in df.columns if nv.BETTING_RE.search(c)]
            entry["betting_columns_present_and_will_be_dropped"] = bad
            if ds == "pbp":
                entry["play_type_values"] = sorted(map(str, df["play_type"].dropna().unique()))
                entry["roof_values"] = sorted(map(str, df.get("roof", []).dropna().unique())) if "roof" in df else []
                entry["surface_values"] = (
                    sorted(map(str, df.get("surface", []).dropna().unique())) if "surface" in df else []
                )
        except Exception as e:
            entry.update(ok=False, error=repr(e))
        report["datasets"][ds] = entry
    return report


def to_json(report: dict) -> str:
    return json.dumps(report, indent=2, default=str)
