"""Recency weights (spec 7.1): exponential decay by game age (per team), current season boosted,
games before a recorded regime change heavily down-weighted."""

from __future__ import annotations

import numpy as np
import pandas as pd


def _ages(plays: pd.DataFrame, team_col: str) -> pd.Series:
    g = plays[[team_col, "game_id", "game_date"]].drop_duplicates()
    g = g.sort_values([team_col, "game_date", "game_id"], ascending=[True, False, False])
    g["age"] = g.groupby(team_col).cumcount()
    return g.set_index([team_col, "game_id"])["age"]


def add_recency_weights(
    plays: pd.DataFrame,
    current_season: int,
    half_life: float = 8.0,
    season_boost: float = 1.25,
    regime_multiplier: float = 0.15,
    regime_changes: dict | None = None,
) -> pd.DataFrame:
    """Adds w_off (weights by the offense team's game age) and w_def (by the defense team's).
    regime_changes: {(team, 'off'|'def'): first_date_of_new_regime}."""
    out = plays.copy()
    for side, col in (("off", "posteam"), ("def", "defteam")):
        ages = _ages(out, col)
        idx = pd.MultiIndex.from_frame(out[[col, "game_id"]])
        age = ages.reindex(idx).to_numpy(dtype=float)
        w = 0.5 ** (age / half_life)
        w = np.where(out["season"].to_numpy() == current_season, w * season_boost, w)
        if regime_changes:
            for (team, s), cutoff in regime_changes.items():
                if s == side:
                    before = (out[col].to_numpy() == team) & (
                        out["game_date"].to_numpy() < np.datetime64(pd.Timestamp(cutoff))
                    )
                    w = np.where(before, w * regime_multiplier, w)
        out[f"w_{side}"] = w
    return out
