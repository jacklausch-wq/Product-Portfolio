"""Pre-game defensive style profiles and a regularized, style-only value adjustment.

FTN charting describes what happened on a play. This module only uses it to build a team's
style profile from games before the game being analyzed. Training rows likewise receive the
defense's profile from games before their own game, so the current play's charted call never
becomes a decision-time feature.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.linear_model import Ridge
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler
from gbtool.features.buckets import FAMILIES

STYLE_METRICS = ("def_blitz_rate", "def_heavy_box_rate", "def_mean_pass_rushers")
STYLE_COUNTS = ("def_style_prior_plays", "def_style_prior_games")
CATEGORICAL = ("family", "down", "dist", "zone", "score", "clock", "posteam", "defteam")
MODEL_METRICS = ("epa", "success", "explosive")
STYLE_MINIMUM_ROWS = 300


def _empty_style(plays: pd.DataFrame) -> pd.DataFrame:
    out = plays.copy()
    for col in STYLE_METRICS + STYLE_COUNTS:
        out[col] = 0.0
    return out


def _play_key(values: pd.Series) -> pd.Series:
    numeric = pd.to_numeric(values, errors="coerce")
    return pd.Series(
        [str(int(n)) if pd.notna(n) and float(n).is_integer() else str(v) for v, n in zip(values, numeric)],
        index=values.index,
        dtype=object,
    )


def _charted_plays(plays: pd.DataFrame, ftn: pd.DataFrame | None) -> pd.DataFrame:
    """Join FTN rows to prepared PBP and make defensible per-play indicators."""
    if ftn is None or ftn.empty:
        return _empty_style(plays)
    need_p = {"game_id", "play_id", "game_date", "defteam", "play_type"}
    need_f = {"nflverse_game_id", "nflverse_play_id", "n_defense_box", "n_blitzers", "n_pass_rushers"}
    if not need_p.issubset(plays.columns) or not need_f.issubset(ftn.columns):
        return _empty_style(plays)

    p = plays.copy()
    f = ftn[list(need_f)].copy()
    p["_gid"] = p.game_id.astype(str)
    p["_pid"] = _play_key(p.play_id)
    f["_gid"] = f.nflverse_game_id.astype(str)
    f["_pid"] = _play_key(f.nflverse_play_id)
    f = f.drop(columns=["nflverse_game_id", "nflverse_play_id"])
    joined = p.merge(f, on=["_gid", "_pid"], how="left", validate="one_to_one")
    for col in ("n_defense_box", "n_blitzers", "n_pass_rushers"):
        joined[col] = pd.to_numeric(joined[col], errors="coerce")

    is_pass = joined.play_type.astype(str).str.lower().eq("pass")
    is_run = joined.play_type.astype(str).str.lower().eq("run")
    # FTN occasionally has anomalous counts; a football defense can field at most 11.
    rushers = joined.n_pass_rushers.clip(0, 11)
    joined["_pass_charted"] = (is_pass & joined.n_blitzers.notna()).astype(float)
    joined["_blitz"] = (is_pass & joined.n_blitzers.fillna(0).clip(0, 11).gt(0)).astype(float)
    joined["_rush_count"] = rushers.where(is_pass, 0).fillna(0)
    joined["_rush_charted"] = (is_pass & rushers.notna()).astype(float)
    joined["_run_charted"] = (is_run & joined.n_defense_box.notna()).astype(float)
    joined["_heavy_box"] = (is_run & joined.n_defense_box.fillna(0).ge(7)).astype(float)
    return joined


def add_pregame_defense_style(plays: pd.DataFrame, ftn: pd.DataFrame | None) -> pd.DataFrame:
    """Attach prior-game blitz, pass-rush, and heavy-box rates to each training play."""
    joined = _charted_plays(plays, ftn)
    if not {"_pass_charted", "game_date", "game_id", "defteam"}.issubset(joined.columns):
        return _empty_style(plays)
    joined["game_date"] = pd.to_datetime(joined.game_date)
    game = (
        joined.groupby(["defteam", "game_id", "game_date"], sort=False, dropna=False)
        .agg(
            _pass_charted=("_pass_charted", "sum"),
            _blitz=("_blitz", "sum"),
            _rush_charted=("_rush_charted", "sum"),
            _rush_count=("_rush_count", "sum"),
            _run_charted=("_run_charted", "sum"),
            _heavy_box=("_heavy_box", "sum"),
        )
        .reset_index()
        .sort_values(["defteam", "game_date", "game_id"], kind="stable")
    )
    counts = ["_pass_charted", "_blitz", "_rush_charted", "_rush_count", "_run_charted", "_heavy_box"]
    prior = game.groupby("defteam", sort=False)[counts].cumsum().groupby(game.defteam, sort=False).shift(1)
    prior = prior.fillna(0.0)
    game["def_blitz_rate"] = np.divide(
        prior["_blitz"], prior["_pass_charted"], out=np.zeros(len(game)), where=prior["_pass_charted"].to_numpy() > 0
    )
    game["def_mean_pass_rushers"] = np.divide(
        prior["_rush_count"], prior["_rush_charted"], out=np.zeros(len(game)), where=prior["_rush_charted"].to_numpy() > 0
    )
    game["def_heavy_box_rate"] = np.divide(
        prior["_heavy_box"], prior["_run_charted"], out=np.zeros(len(game)), where=prior["_run_charted"].to_numpy() > 0
    )
    game["def_style_prior_plays"] = prior["_pass_charted"] + prior["_run_charted"]
    game["def_style_prior_games"] = game.groupby("defteam", sort=False).cumcount()
    style = game[["defteam", "game_id", *STYLE_METRICS, *STYLE_COUNTS]]
    out = plays.merge(style, on=["defteam", "game_id"], how="left", validate="many_to_one")
    for col in STYLE_METRICS + STYLE_COUNTS:
        out[col] = pd.to_numeric(out[col], errors="coerce").fillna(0.0)
    return out


def _with_interactions(frame: pd.DataFrame) -> pd.DataFrame:
    x = frame.copy()
    family = x["family"].astype(str)
    for fam in ("pass_short", "pass_medium", "pass_deep"):
        m = family.eq(fam).astype(float)
        x[f"blitz_{fam}"] = x.def_blitz_rate * m
        x[f"rushers_{fam}"] = x.def_mean_pass_rushers * m
    for fam in ("run_inside", "run_edge"):
        x[f"box_{fam}"] = x.def_heavy_box_rate * family.eq(fam).astype(float)
    # The interactions are the only numeric model features. Sample-size columns are diagnostics only.
    return x


@dataclass
class DefenseStyleModel:
    """Out-of-sample style effects, separate from the existing offense/defense profile estimate."""

    train: pd.DataFrame
    ftn: pd.DataFrame | None
    alpha: float = 30.0
    minimum_rows: int = STYLE_MINIMUM_ROWS
    minimum_charted_plays: int = 30
    minimum_charted_games: int = 2

    def __post_init__(self):
        self.rows = add_pregame_defense_style(self.train, self.ftn)
        self.available = len(self.rows) >= self.minimum_rows and self.ftn is not None and not self.ftn.empty
        self.models: dict[str, Pipeline] = {}
        self.neutral: dict[str, float] = {}
        self.team_style: dict[str, dict] = {}
        self._delta_cache: dict[tuple, dict[str, float]] = {}
        self._build_current_profiles()
        if not self.available:
            return

        past = self.rows[self.rows.def_style_prior_plays > 0].copy()
        if len(past) < self.minimum_rows:
            self.available = False
            return
        snapshots = past.drop_duplicates(["defteam", "game_id"])
        for key in STYLE_METRICS:
            vals = pd.to_numeric(snapshots[key], errors="coerce").dropna()
            self.neutral[key] = float(vals.mean()) if len(vals) else 0.0
        x = _with_interactions(past)
        category_cols = list(CATEGORICAL)
        numeric_cols = [c for c in x.columns if c.startswith(("blitz_", "rushers_", "box_"))]
        transformer = ColumnTransformer(
            [
                ("category", OneHotEncoder(handle_unknown="ignore"), category_cols),
                ("style", StandardScaler(), numeric_cols),
            ],
            sparse_threshold=1.0,
        )
        weights = pd.to_numeric(past.get("w_def", 1.0), errors="coerce")
        if not isinstance(weights, pd.Series):
            weights = pd.Series(float(weights), index=past.index)
        weights = weights.fillna(1.0).clip(lower=0.01).to_numpy()
        for target in MODEL_METRICS:
            if target not in past:
                continue
            valid = pd.to_numeric(past[target], errors="coerce").notna()
            model = Pipeline(
                [
                    ("features", transformer),
                    ("ridge", Ridge(alpha=self.alpha, solver="lsqr")),
                ]
            )
            model.fit(x.loc[valid], past.loc[valid, target].astype(float), ridge__sample_weight=weights[valid.to_numpy()])
            self.models[target] = model
        self.available = bool(self.models)

    def _build_current_profiles(self) -> None:
        if self.ftn is None or self.ftn.empty:
            return
        merged = _charted_plays(self.train, self.ftn)
        if "_pass_charted" not in merged:
            return
        for team, g in merged.groupby("defteam", sort=False):
            weights = (
                pd.to_numeric(g["w_def"], errors="coerce").fillna(1.0).clip(lower=0.0)
                if "w_def" in g
                else pd.Series(1.0, index=g.index)
            )
            pass_n = float((g["_pass_charted"] * weights).sum())
            run_n = float((g["_run_charted"] * weights).sum())
            rush_n = float((g["_rush_charted"] * weights).sum())
            self.team_style[str(team)] = {
                "blitz_rate": float((g["_blitz"] * weights).sum() / pass_n) if pass_n else 0.0,
                "heavy_box_rate": float((g["_heavy_box"] * weights).sum() / run_n) if run_n else 0.0,
                "mean_pass_rushers": float((g["_rush_count"] * weights).sum() / rush_n) if rush_n else 0.0,
                "charted_plays": int((g["_pass_charted"] + g["_run_charted"]).sum()),
                "charted_games": int(g.loc[(g["_pass_charted"] + g["_run_charted"]) > 0, "game_id"].nunique()),
            }

    def profile(self, defense: str) -> dict:
        p = self.team_style.get(str(defense))
        if p is None:
            return {"available": False, "defense": str(defense), "charted_plays": 0, "charted_games": 0}
        return {"available": bool(p["charted_plays"]), "defense": str(defense), **p}

    def deltas_for_state(self, state, families: tuple[str, ...]) -> dict[str, dict[str, float]]:
        empty = {family: {} for family in families}
        if not self.available or not self.models:
            return empty
        buckets = state.buckets()
        cache_key = (state.posteam, state.defteam, *(buckets[k] for k in ("down", "dist", "zone", "score", "clock")))
        if cache_key in self._delta_cache:
            return self._delta_cache[cache_key]
        profile = self.team_style.get(str(state.defteam))
        if not profile or profile["charted_plays"] < self.minimum_charted_plays:
            self._delta_cache[cache_key] = empty
            return empty
        if profile["charted_games"] < self.minimum_charted_games:
            self._delta_cache[cache_key] = empty
            return empty
        actual_rows, neutral_rows = [], []
        for family in families:
            values = {
                "family": family,
                **buckets,
                "posteam": state.posteam,
                "defteam": state.defteam,
                "def_blitz_rate": profile["blitz_rate"],
                "def_heavy_box_rate": profile["heavy_box_rate"],
                "def_mean_pass_rushers": profile["mean_pass_rushers"],
            }
            neutral = dict(values)
            neutral.update(self.neutral)
            actual_rows.append(values)
            neutral_rows.append(neutral)
        actual = pd.DataFrame(actual_rows)
        baseline = pd.DataFrame(neutral_rows)
        xa, xn = _with_interactions(actual), _with_interactions(baseline)
        preds_actual = {metric: self.models[metric].predict(xa) for metric in self.models}
        preds_neutral = {metric: self.models[metric].predict(xn) for metric in self.models}
        result = {
            family: {metric: float(preds_actual[metric][i] - preds_neutral[metric][i]) for metric in self.models}
            for i, family in enumerate(families)
        }
        self._delta_cache[cache_key] = result
        return result

    def deltas(self, state, family: str) -> dict[str, float]:
        return self.deltas_for_state(state, FAMILIES).get(family, {})
