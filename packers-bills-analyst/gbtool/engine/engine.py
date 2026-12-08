"""Engine facade: the single object the UI, the console, the API and the replay harness all call
(same code path as live). Built strictly from data before the as-of date (asserted)."""

from __future__ import annotations

import hashlib
import math
from pathlib import Path

import numpy as np
import pandas as pd

from gbtool.engine.matchup import MatchupEngine
from gbtool.engine.recommend import objective_for, recommend
from gbtool.engine.verdict import verdict
from gbtool.engine.weights import add_recency_weights
from gbtool.engine.would import WouldModel
from gbtool.engine.eor import EORModel
from gbtool.engine.defense_style import DefenseStyleModel
from gbtool.replay.state import PreSnapState, require_presnap
from gbtool.schedule import GameContext, assert_as_of


def code_version_hash() -> str:
    """Hash of the gbtool source tree (used in every log line)."""
    h = hashlib.sha256()
    for p in sorted(Path(__file__).resolve().parents[1].rglob("*.py")):
        h.update(p.read_bytes())
    return h.hexdigest()[:12]


def _py(o):
    if isinstance(o, dict):
        return {k: _py(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [_py(v) for v in o]
    if isinstance(o, np.ndarray):
        return _py(o.tolist())
    if isinstance(o, (np.floating,)):
        return float(o) if math.isfinite(float(o)) else None
    if isinstance(o, float) and not math.isfinite(o):
        return None
    if isinstance(o, (np.integer,)):
        return int(o)
    if isinstance(o, (np.bool_,)):
        return bool(o)
    if isinstance(o, pd.Timestamp):
        return o.isoformat()
    return o


class Engine:
    def __init__(
        self,
        plays: pd.DataFrame,
        dropbacks: pd.DataFrame,
        cfg: dict,
        as_of: pd.Timestamp | GameContext,
        current_season: int | None = None,
        regime_changes: dict | None = None,
        data_version: str | None = None,
        context: GameContext | None = None,
        ftn: pd.DataFrame | None = None,
    ):
        self.cfg = cfg
        self.as_of = as_of.as_of if isinstance(as_of, GameContext) else pd.Timestamp(as_of).normalize()
        self.context = context or (as_of if isinstance(as_of, GameContext) else None)
        assert_as_of(plays, self.as_of)
        assert_as_of(dropbacks, self.as_of)
        if ftn is not None and not ftn.empty:
            assert_as_of(ftn, self.as_of)
        season = int(current_season if current_season is not None else cfg["season"])
        self.current_season = season
        rc = cfg["recency"]
        weighted = add_recency_weights(
            plays,
            season,
            rc["half_life_games"],
            rc["current_season_boost"],
            rc["regime_change_multiplier"],
            regime_changes,
        )
        weighted_dropbacks = add_recency_weights(
            dropbacks,
            season,
            rc["half_life_games"],
            rc["current_season_boost"],
            rc["regime_change_multiplier"],
            regime_changes,
        )
        self.plays = weighted
        season_plays = weighted[pd.to_numeric(weighted["season"], errors="coerce") == season].copy()
        season_dropbacks = weighted_dropbacks[
            pd.to_numeric(weighted_dropbacks["season"], errors="coerce") == season
        ].copy()
        self.current_season_plays = season_plays
        self.current_season_dropbacks = season_dropbacks
        season_ftn = ftn
        if ftn is not None and not ftn.empty and not season_plays.empty and "nflverse_game_id" in ftn:
            season_game_ids = set(season_plays["game_id"].astype(str))
            season_ftn = ftn[ftn["nflverse_game_id"].astype(str).isin(season_game_ids)].copy()
        self.defense_style = DefenseStyleModel(
            season_plays,
            season_ftn,
            alpha=float(cfg.get("defense_style", {}).get("ridge_alpha", 30.0)),
            minimum_rows=int(cfg.get("defense_style", {}).get("min_training_rows", 300)),
            minimum_charted_plays=int(cfg.get("defense_style", {}).get("min_charted_plays", 30)),
            minimum_charted_games=int(cfg.get("defense_style", {}).get("min_charted_games", 2)),
        ) if cfg.get("defense_style", {}).get("enabled", True) else None
        self.matchup = MatchupEngine(season_plays, season_dropbacks, cfg, self.defense_style)
        self.would_model = WouldModel(weighted, cfg)
        self.eor_model = EORModel(season_plays, cfg)
        self.data_version = data_version or f"as_of={self.as_of.date()}"
        self.code_hash = code_version_hash()

    @require_presnap
    def would(self, state: PreSnapState) -> dict:
        result = self.would_model.predict_state(state, interval=self.cfg["bootstrap"]["interval"])
        seasons = sorted(pd.to_numeric(self.plays["season"], errors="coerce").dropna().astype(int).unique().tolist())
        result["history_seasons"] = seasons
        result["current_season"] = self.current_season
        result["current_season_weight"] = float(self.cfg["recency"]["current_season_boost"])
        return result

    @require_presnap
    def could(self, state: PreSnapState, draws: int | None = None, use_defense_style: bool = True) -> tuple:
        B = self.cfg["bootstrap"]["draws"] if draws is None else draws
        est = self.matchup.estimate(state, draws=B, use_defense_style=use_defense_style)
        # Current context effects are pooled across the league. Do not apply them
        # until team-specific samples exist; keep the supplied context visible.
        obj = objective_for(state, self.cfg, est.bucket)
        rec = recommend(est, obj, self.cfg)
        rec["outcome_season"] = self.current_season
        return est, rec, obj

    @require_presnap
    def analyze(
        self,
        state: PreSnapState,
        draws: int | None = None,
        staff_status: str | None = None,
        use_defense_style: bool = True,
    ) -> dict:
        w = self.would(state)
        est, rec, obj = self.could(state, draws, use_defense_style)
        ver = verdict(est, w, rec["mix"], obj, self.cfg)
        eor = self.eor_model.score(est)
        out = {
            "state": state.to_dict(),
            "bucket": est.bucket,
            "objective": obj,
            "would": w,
            "analysis_windows": {
                "would_tendencies": f"all available seasons, with {self.current_season} heavily weighted",
                "could_outcomes": f"{self.current_season} regular season only",
                "defense_style": f"{self.current_season} prior-game charting only",
            },
            "could": rec,
            "defense_style": est.defense_style,
            "verdict": ver,
            "eor": eor,
            "adjustments_applied": {
                "status": "team-specific estimates; context adjustments unavailable",
                "items": [
                    *[item for fe in est.families.values() for item in fe.adjustments],
                    {"status": "weather and venue context shown but not adjusted; no verified team-specific sample"},
                    {"status": "injury effects unavailable; no unreported injuries inferred"},
                ],
            },
            "context": self.context.__dict__ if self.context else None,
            "data_version": self.data_version,
            "code_hash": self.code_hash,
            "staff_status": staff_status,
            "labels": ["Recommended based on history.", "Public data cannot see personnel, game plan, or film."],
        }
        return _py(out)
