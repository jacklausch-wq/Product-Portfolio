"""Career chain weights for coach-aware priors (spec 7.8). Attribution of plays to stints (by team,
season, week range, side of ball) is milestone 4+; the weight rule is implemented and tested here.

Weights: same coach + same team + same role 1.0; same coach, other team, same role 0.6;
different role (HC vs coordinator) 0.4; times exponential decay by age with a 2-season half-life.
All values are config-tunable by backtest."""

from __future__ import annotations

import pandas as pd

DEFAULT_WEIGHTS = {
    "same_team_same_role": 1.0,
    "other_team_same_role": 0.6,
    "different_role": 0.4,
    "half_life_seasons": 2.0,
    "efficiency_other_team": 0.2,
    "prior_cap_plays": 150,
}

OFFENSE_ROLES = {"HC", "OC", "OFF_PC"}
DEFENSE_ROLES = {"DC", "DEF_PC"}


def load_careers(path) -> pd.DataFrame:
    cols = ["person", "team", "role", "season_start", "season_end", "source_url", "verified"]
    try:
        df = pd.read_csv(path, dtype=str).fillna("")
    except (FileNotFoundError, pd.errors.EmptyDataError):
        df = pd.DataFrame(columns=cols)
    for c in ("season_start", "season_end"):
        df[c] = pd.to_numeric(df.get(c), errors="coerce")
    return df


def stints_in_lookback(careers: pd.DataFrame, person: str, season: int, lookback: int = 5) -> pd.DataFrame:
    c = careers[careers["person"] == person]
    return c[(c["season_end"] >= season - lookback) & (c["season_start"] < season + 1)]


def tendency_weight(
    stint_team: str,
    stint_role: str,
    stint_season: int,
    target_team: str,
    target_role: str,
    target_season: int,
    w: dict | None = None,
) -> float:
    w = {**DEFAULT_WEIGHTS, **(w or {})}
    same_role = stint_role == target_role
    if not same_role:
        base = w["different_role"]
    elif stint_team == target_team:
        base = w["same_team_same_role"]
    else:
        base = w["other_team_same_role"]
    age = max(0, target_season - stint_season)
    return base * 0.5 ** (age / w["half_life_seasons"])
