"""Team-only matchup estimates with cluster bootstrap by game.

Offense estimates come from that team's own outcomes; defense estimates come from that opponent's
own allowed outcomes. No league means enter the live prediction path.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from gbtool.engine.profiles import METRICS, RATE_METRICS, Overhead
from gbtool.engine.defense_style import DefenseStyleModel
from gbtool.features.buckets import FAMILIES, HIERARCHY, LEVEL_NAMES, PASS_FAMILIES
from gbtool.replay.state import PreSnapState, require_presnap


@dataclass
class _Arrays:
    g: np.ndarray
    w: np.ndarray
    x: dict
    cols: dict
    n_games: int


@dataclass
class FamilyEstimate:
    family: str
    level: int
    level_name: str
    low_confidence: bool
    n_eff_off: float
    n_eff_def: float
    league_n: int
    point: dict  # metric -> float (conditional on a non-sack pass attempt / a run)
    draws: dict  # metric -> ndarray (B,) or empty
    adjustments: list = field(default_factory=list)
    style_delta: dict = field(default_factory=dict)


@dataclass
class SituationEstimate:
    bucket: dict
    families: dict[str, FamilyEstimate]
    overhead: dict
    n_draws: int
    skipped: dict  # family -> reason (no league data at any level)
    defense_style: dict = field(default_factory=dict)


class MatchupEngine:
    def __init__(
        self, plays: pd.DataFrame, dropbacks: pd.DataFrame, cfg: dict,
        defense_style: DefenseStyleModel | None = None,
    ):
        self.cfg = cfg
        self.plays = plays
        self.overhead = Overhead(dropbacks)
        self.a_off = float(cfg["matchup_engine"]["a_off"])
        self.a_def = float(cfg["matchup_engine"]["a_def"])
        self.min_neff = float(cfg["thresholds"]["min_n_eff_team"])
        self.min_league = float(cfg["thresholds"]["min_n_league"])
        self.defense_style = defense_style
        self._cache: dict = {}
        self._games: dict = {}

    # ------------------------------------------------------------ data access
    def _team_games(self, side: str, team: str) -> pd.Index:
        key = (side, team)
        if key not in self._games:
            col = "posteam" if side == "off" else "defteam"
            self._games[key] = pd.Index(sorted(self.plays.loc[self.plays[col] == team, "game_id"].unique()))
        return self._games[key]

    def _arrays(self, side: str, team: str, fam: str) -> _Arrays:
        key = (side, team, fam)
        if key not in self._cache:
            col, wcol = ("posteam", "w_off") if side == "off" else ("defteam", "w_def")
            sub = self.plays[(self.plays[col] == team) & (self.plays["family"] == fam)]
            games = self._team_games(side, team)
            self._cache[key] = _Arrays(
                g=games.get_indexer(sub["game_id"]),
                w=sub[wcol].to_numpy(dtype=float),
                x={m: sub[m].to_numpy(dtype=float) for m in METRICS},
                cols={c: sub[c].to_numpy(dtype=object) for c in ("down", "dist", "zone", "score", "clock")},
                n_games=len(games),
            )
        return self._cache[key]

    @staticmethod
    def _mask(A: _Arrays, level: int, bk: dict) -> np.ndarray:
        m = np.ones(len(A.g), dtype=bool)
        for k in HIERARCHY[level]:
            m &= A.cols[k] == bk[k]
        return m

    # ------------------------------------------------------------ level choice
    def _neff_point(self, side: str, team: str, fam: str, level: int, bk: dict) -> float:
        A = self._arrays(side, team, fam)
        m = self._mask(A, level, bk)
        sw, sw2 = A.w[m].sum(), (A.w[m] ** 2).sum()
        return float(sw**2 / sw2) if sw2 > 0 else 0.0

    def choose_level(self, off: str, de: str, fam: str, bk: dict):
        """Finest team-specific level with adequate samples; otherwise coarsest team history."""
        for L in range(len(HIERARCHY)):
            no, nd = self._neff_point("off", off, fam, L, bk), self._neff_point("def", de, fam, L, bk)
            if min(no, nd) >= self.min_neff:
                return L, no, nd, False
        for L in range(len(HIERARCHY) - 1, -1, -1):
            no, nd = self._neff_point("off", off, fam, L, bk), self._neff_point("def", de, fam, L, bk)
            if no > 0 and nd > 0:
                return L, no, nd, True
        return None

    def _team_values(self, side: str, team: str, fam: str, bk: dict, level: int, Mult: np.ndarray) -> dict:
        """Weighted team metric means with bootstrap resampling by game."""
        A = self._arrays(side, team, fam)
        mask = self._mask(A, level, bk)
        B = Mult.shape[0]
        out = {m: np.full(B, np.nan) for m in METRICS}
        if not mask.any():
            return out
        gm, wm = A.g[mask], A.w[mask]
        total_w = Mult @ np.bincount(gm, weights=wm, minlength=A.n_games)
        good = total_w > 0
        for metric in METRICS:
            total_x = Mult @ np.bincount(gm, weights=wm * A.x[metric][mask], minlength=A.n_games)
            out[metric][good] = total_x[good] / total_w[good]
            # A bootstrap draw may omit every game containing this sparse cell.
            # Keep that draw finite using this team's observed cell mean, never a league value.
            if not good.all():
                out[metric][~good] = np.average(A.x[metric][mask], weights=wm)
        return out

    # ------------------------------------------------------------ public
    @require_presnap
    def estimate(
        self,
        state: PreSnapState,
        draws: int = 0,
        rng: np.random.Generator | None = None,
        use_defense_style: bool = True,
    ) -> SituationEstimate:
        thr = self.cfg["thresholds"]
        bk = state.buckets(thr["late_q4_seconds"], thr["end_of_half_seconds"])
        off, de = state.posteam, state.defteam
        rng = rng or np.random.default_rng(self.cfg["bootstrap"]["seed"])
        g_off, g_def = len(self._team_games("off", off)), len(self._team_games("def", de))
        if g_off == 0 or g_def == 0:
            raise ValueError(f"no training games for {off} offense or {de} defense before the as-of date")
        ones_off, ones_def = np.ones((1, g_off)), np.ones((1, g_def))
        if draws > 0:
            M_off = rng.multinomial(g_off, np.full(g_off, 1.0 / g_off), size=draws).astype(float)
            M_def = rng.multinomial(g_def, np.full(g_def, 1.0 / g_def), size=draws).astype(float)
        style_deltas = (
            self.defense_style.deltas_for_state(state, FAMILIES)
            if use_defense_style and self.defense_style is not None
            else {}
        )
        fams, skipped = {}, {}
        for fam in FAMILIES:
            pick = self.choose_level(off, de, fam, bk)
            if pick is None:
                skipped[fam] = "insufficient team-specific offense or defense history"
                continue
            L, no, nd, low = pick
            def combine(Mo, Md):
                so = self._team_values("off", off, fam, bk, L, Mo)
                sd = self._team_values("def", de, fam, bk, L, Md)
                out = {}
                for m in METRICS:
                    v = (self.a_off * so[m] + self.a_def * sd[m]) / (self.a_off + self.a_def)
                    out[m] = np.clip(v, 0.0, 1.0) if m in RATE_METRICS else v
                return out

            point = {m: float(v[0]) for m, v in combine(ones_off, ones_def).items()}
            dr = combine(M_off, M_def) if draws > 0 else {}
            style_delta = style_deltas.get(fam, {})
            for metric, delta in style_delta.items():
                if metric not in point:
                    continue
                point[metric] += delta
                if metric in RATE_METRICS:
                    point[metric] = float(np.clip(point[metric], 0.0, 1.0))
                if metric in dr:
                    dr[metric] += delta
                    if metric in RATE_METRICS:
                        dr[metric] = np.clip(dr[metric], 0.0, 1.0)
            style_note = [
                {"source": "prior-game FTN defensive style", "metric": metric, "applied_delta": float(delta)}
                for metric, delta in style_delta.items()
            ]
            fams[fam] = FamilyEstimate(
                fam, L, LEVEL_NAMES[L], low, no, nd, 0, point, dr,
                adjustments=style_note, style_delta=style_delta,
            )  # milestone 5: environment + injury adjustments
        profile = (
            self.defense_style.profile(de)
            if self.defense_style is not None
            else {"available": False, "defense": de, "charted_plays": 0, "charted_games": 0}
        )
        profile["model_applied"] = bool(
            use_defense_style and self.defense_style is not None and self.defense_style.available
            and profile.get("charted_plays", 0) >= self.defense_style.minimum_charted_plays
            and profile.get("charted_games", 0) >= self.