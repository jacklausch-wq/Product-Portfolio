"""WOULD: the selected offense's own historical play-family mix, by situation."""

from __future__ import annotations

import numpy as np
import pandas as pd

from gbtool.features.buckets import FAMILIES, HIERARCHY, PASS_FAMILIES, RUN_FAMILIES
from gbtool.replay.state import PreSnapState, require_presnap

EPS = 1e-6


def log_loss(P: np.ndarray, y: np.ndarray) -> float:
    return float(-np.log(np.clip(P[np.arange(len(y)), y], EPS, 1)).mean())


def brier(P: np.ndarray, y: np.ndarray) -> float:
    Y = np.eye(P.shape[1])[y]
    return float(((P - Y) ** 2).sum(axis=1).mean())


def top1(P: np.ndarray, y: np.ndarray) -> float:
    return float((P.argmax(axis=1) == y).mean())


def family_index(series: pd.Series) -> np.ndarray:
    return series.map({f: i for i, f in enumerate(FAMILIES)}).to_numpy(dtype=int)


def _lookup(table: pd.DataFrame, X: pd.DataFrame, keys: list[str]) -> np.ndarray:
    merged = X[keys].merge(table.reset_index(), on=keys, how="left")
    return merged[list(FAMILIES)].to_numpy(dtype=float)


class WouldModel:
    def __init__(self, plays: pd.DataFrame, cfg: dict):
        self.k = float(cfg["would"]["k"])
        min_n = int(cfg["would"]["min_n_league"])
        self.league_top = plays.groupby("family").size().reindex(FAMILIES, fill_value=0).to_numpy(float)
        self.league_top = self.league_top / self.league_top.sum()
        self.team_top = (
            plays.groupby(["posteam", "family"])["w_off"].sum().unstack(fill_value=0)
            .reindex(columns=FAMILIES, fill_value=0)
        )
        self.league_prob, self.team_cnt = {}, {}
        for L, keys in enumerate(HIERARCHY):
            if not keys:
                self.team_cnt[L] = self.team_top
                continue
            c = plays.groupby([*keys, "family"]).size().unstack(fill_value=0).reindex(columns=FAMILIES, fill_value=0)
            n = c.sum(axis=1)
            prob = c.div(n, axis=0)
            self.league_prob[L] = prob[n >= min_n]
            self.team_cnt[L] = (
                plays.groupby(["posteam", *keys, "family"])["w_off"]
                .sum()
                .unstack(fill_value=0)
                .reindex(columns=FAMILIES, fill_value=0)
            )
        # baseline A: team x season family distribution (unweighted)
        ts = (
            plays.groupby(["posteam", "season", "family"])
            .size()
            .unstack(fill_value=0)
            .reindex(columns=FAMILIES, fill_value=0)
        )
        self.team_season = ts.div(ts.sum(axis=1), axis=0)
        self.team_n_eff = plays.groupby("posteam")["w_off"].agg(lambda w: float(w.sum() ** 2 / (w**2).sum()))

    # ------------------------------------------------------------ vectorized predictions
    def predict_frame(self, X: pd.DataFrame) -> np.ndarray:
        """X needs posteam plus the bucket columns down, dist, zone, score, clock. Returns (n, 5)."""
        k = self.k
        top = self.team_top.reindex(X["posteam"]).fillna(0.0).to_numpy()
        if np.any(top.sum(axis=1) == 0):
            raise ValueError("team-specific WOULD history is unavailable for one or more offenses")
        P = top / top.sum(axis=1, keepdims=True)
        for L in range(len(HIERARCHY) - 2, -1, -1):
            keys = list(HIERARCHY[L])
            tm = self.team_cnt[L].reset_index()
            cnt = (
                X[["posteam", *keys]]
                .merge(tm, on=["posteam", *keys], how="left")[list(FAMILIES)]
                .fillna(0.0)
                .to_numpy()
            )
            P = (cnt + k * P) / (cnt.sum(axis=1) + k)[:, None]
        return P / P.sum(axis=1, keepdims=True)

    def baseline_b(self, X: pd.DataFrame) -> np.ndarray:
        """League situation average: (down, dist) -> (down) -> overall."""
        out = np.tile(self.league_top, (len(X), 1))
        for L in (3, 2):
            lg = _lookup(self.league_prob[L], X, list(HIERARCHY[L]))
            ok = ~np.isnan(lg).any(axis=1)
            out = np.where(ok[:, None], np.nan_to_num(lg), out)
        return out

    def baseline_a(self, X: pd.DataFrame) -> np.ndarray:
        """Team's own season-average family distribution; never substitutes a league average."""
        ts = self.team_season
        out = np.full((len(X), len(FAMILIES)), np.nan)
        for delta in (1, 0):  # fill last season first, then overwrite with the current season
            idx = pd.MultiIndex.from_arrays([X["posteam"].to_numpy(), X["season"].to_numpy() - delta])
            vals = ts.reindex(idx).to_numpy(dtype=float)
            ok = ~np.isnan(vals).any(axis=1)
            out = np.where(ok[:, None], np.nan_to_num(vals), out)
        return out

    # ------------------------------------------------------------ single state
    @require_presnap
    def predict_state(
        self, state: PreSnapState, cfg: dict | None = None, interval: float = 0.80, seed: int = 7
    ) -> dict:
        bk = state.buckets()
        X = pd.DataFrame([{"posteam": state.posteam, **bk}])
        p = self.predict_frame(X)[0]
        n_eff = float(self.team_n_eff.get(state.posteam, 0.0))
        rng = np.random.default_rng(seed)
        lo_q, hi_q = (1 - interval) / 2 * 100, 100 - (1 - interval) / 2 * 100
        ivals = {}
        for i, f in enumerate(FAMILIES):
            s = max(n_eff * 0.15, 10.0) + self.k  # crude: the cell, not the whole team, carries the info
            draws = rng.beta(max(p[i] * s, 1e-3), max((1 - p[i]) * s, 1e-3), size=2000)
            ivals[f] = [float(np.percentile(draws, lo_q)), float(np.percentile(draws, hi_q))]
        probs = {f: float(p[i]) for i, f in enumerate(FAMILIES)}
        return {
            "probs": probs,
            "intervals": ivals,
            "run_rate": float(sum(probs[f] for f in RUN_FAMILIES)),
            "pass_rate": float(sum(probs[f] for f in PASS_FAMILIES)),
            "top": max(probs, key=probs.get),
            "team_n_eff": n_eff,
            "note": "Interval is approximate (Beta draw). TODO: bootstrap by game.",
        }
