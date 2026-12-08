"""Walk-forward backtest (spec section 15). Implemented here: WOULD vs baselines A and B, rebuilt as-of
each week, with the last N weeks held out (reported separately, never used for tuning).
TODO (milestones 4-8): COULD aggregate checks, EOR calibration/lift, learning-curve PNG, scorecard markdown."""

from __future__ import annotations

import numpy as np
import pandas as pd

from gbtool.engine.weights import add_recency_weights
from gbtool.engine.would import WouldModel, brier, family_index, log_loss, top1


def would_backtest(plays: pd.DataFrame, cfg: dict, test_seasons: list[int], min_train_games: int = 1) -> dict:
    """plays: prepared family plays (see features.plays.prepare_plays). Returns per-week and summary tables."""
    plays = plays.copy()
    weeks = (
        plays[plays["season"].isin(test_seasons)][["season", "week", "game_date"]]
        .groupby(["season", "week"])["game_date"]
        .min()
        .reset_index()
        .sort_values(["season", "week"])
    )
    rc, rows = cfg["recency"], []
    for _, w in weeks.iterrows():
        train = plays[plays["game_date"] < w["game_date"]]
        test = plays[(plays["season"] == w["season"]) & (plays["week"] == w["week"])]
        if train["game_id"].nunique() < min_train_games or test.empty:
            continue
        tw = add_recency_weights(
            train, int(w["season"]), rc["half_life_games"], rc["current_season_boost"], rc["regime_change_multiplier"]
        )
        model = WouldModel(tw, cfg)
        y = family_index(test["family"])
        preds = {
            "blend": model.predict_frame(test),
            "A_team_season": model.baseline_a(test),
            "B_league_situation": model.baseline_b(test),
        }
        for name, P in preds.items():
            rows.append(
                {
                    "season": int(w["season"]),
                    "week": int(w["week"]),
                    "model": name,
                    "n": len(test),
                    "log_loss": log_loss(P, y),
                    "brier": brier(P, y),
                    "top1": top1(P, y),
                }
            )
    per_week = pd.DataFrame(rows)
    if per_week.empty:
        return {"per_week": per_week, "summary": per_week, "holdout": per_week}
    last = per_week[["season", "week"]].drop_duplicates().tail(int(cfg["backtest"]["holdout_weeks"]))
    is_hold = per_week.set_index(["season", "week"]).index.isin(last.set_index(["season", "week"]).index)

    def wavg(group):
        values = {c: np.average(group[c], weights=group["n"]) for c in ("log_loss", "brier", "top1")}
        values["n"] = group["n"].sum()
        return pd.Series(values)

    return {
        "per_week": per_week,
        "summary": per_week[~is_hold].groupby("model").apply(wavg),
        "holdout": per_week[is_hold].groupby("model").apply(wavg),
    }
