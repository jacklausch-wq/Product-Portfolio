"""League baselines, team-cell aggregation, shrinkage constants (spec 7.1-7.3) and the dropback overhead."""

from __future__ import annotations

import numpy as np
import pandas as pd

from gbtool.engine.shrinkage import method_of_moments_k
from gbtool.features.buckets import FAMILIES, HIERARCHY

METRICS = ["epa", "wpa", "success", "explosive", "yards_gained", "interception", "fumble_lost"]
RATE_METRICS = {"success", "explosive", "interception", "fumble_lost"}
DEFAULT_K = 200.0


def agg_cells(df: pd.DataFrame, group_cols: list[str], wcol: str | None = None) -> pd.DataFrame:
    """Weighted cell statistics: n (count), w (sum of weights), n_eff (Kish), mean_*, var_*."""
    w = np.ones(len(df)) if wcol is None else df[wcol].to_numpy(dtype=float)
    tmp = pd.DataFrame({c: df[c].to_numpy() for c in group_cols})
    tmp["w"], tmp["w2"], tmp["n"] = w, w**2, 1.0
    for m in METRICS:
        x = df[m].to_numpy(dtype=float)
        tmp[f"s_{m}"], tmp[f"q_{m}"] = w * x, w * x * x
    out = tmp.groupby(group_cols, observed=True, sort=False).sum()
    out["n_eff"] = np.where(out["w2"] > 0, out["w"] ** 2 / out["w2"].where(out["w2"] > 0, 1.0), 0.0)
    for m in METRICS:
        mean = out[f"s_{m}"] / out["w"]
        out[f"mean_{m}"] = mean
        out[f"var_{m}"] = (out[f"q_{m}"] / out["w"] - mean**2).clip(lower=0)
    return out


def _norm_key(k) -> tuple:
    return k if isinstance(k, tuple) else (k,)


class ProfileSet:
    """League cells per hierarchy level plus method-of-moments k per (side, level, family, metric)."""

    def __init__(self, plays: pd.DataFrame):
        self.plays = plays
        self.league: dict[int, pd.DataFrame] = {}
        self.league_lookup: dict[int, dict] = {}
        for L, keys in enumerate(HIERARCHY):
            tab = agg_cells(plays, ["family", *keys])
            self.league[L] = tab
            self.league_lookup[L] = {_norm_key(k): v for k, v in tab.to_dict("index").items()}
        self.ks = {"off": {}, "def": {}}
        self._estimate_ks()

    def league_cell(self, level: int, family: str, bk: dict) -> dict | None:
        key = (family, *[bk[k] for k in HIERARCHY[level]])
        return self.league_lookup[level].get(key)

    def _estimate_ks(self) -> None:
        for side, tcol, wcol in (("off", "posteam", "w_off"), ("def", "defteam", "w_def")):
            for L, keys in enumerate(HIERARCHY):
                team = agg_cells(self.plays, [tcol, "family", *keys], wcol).reset_index()
                lg = self.league[L].reset_index()
                lg_cols = ["family", *keys, *[f"mean_{m}" for m in METRICS]]
                for fam in FAMILIES:
                    tf, lf = team[team["family"] == fam], lg[lg["family"] == fam]
                    if tf.empty or lf.empty:
                        continue
                    merged = tf.merge(lf[lg_cols], on=["family", *keys], suffixes=("", "_lg"))
                    for m in METRICS:
                        within = float(np.average(lf[f"var_{m}"], weights=lf["n"]))
                        dev = (merged[f"mean_{m}"] - merged[f"mean_{m}_lg"]).to_numpy()
                        self.ks[side][(L, fam, m)] = method_of_moments_k(dev, merged["n_eff"].to_numpy(), within)


class Overhead:
    """Team-specific dropback overhead: offense sack/scramble rates and opponent pressure outcomes."""

    LEVELS = [("down", "dist"), ("down",), ()]

    def __init__(self, dropbacks: pd.DataFrame, min_n: int = 1):
        self.min_n = min_n
        self.data = dropbacks.copy()

    @staticmethod
    def _cell(g: pd.DataFrame) -> dict:
        sk, sc = g[g["is_sack"] == 1], g[g["is_scramble"] == 1]
        sack_yards = pd.to_numeric(sk.get("yards_gained", pd.Series(index=sk.index, dtype=float)), errors="coerce")
        scramble_yards = pd.to_numeric(sc.get("yards_gained", pd.Series(index=sc.index, dtype=float)), errors="coerce")
        return {
            "n": len(g),
            "sack_rate": float(g["is_sack"].mean()),
            "scramble_rate": float(g["is_scramble"].mean()),
            "epa_sack": float(sk["epa"].mean()) if len(sk) else np.nan,
            "epa_scramble": float(sc["epa"].mean()) if len(sc) else np.nan,
            "wpa_sack": float(sk["wpa"].mean()) if len(sk) else np.nan,
            "wpa_scramble": float(sc["wpa"].mean()) if len(sc) else np.nan,
            "yards_sack": float(sack_yards.mean()) if sack_yards.notna().any() else np.nan,
            "yards_scramble": float(scramble_yards.mean()) if scramble_yards.notna().any() else np.nan,
        }

    def get(self, bk: dict, posteam: str, defteam: str) -> dict:
        def team_cell(team_col: str, team: str):
            subset = self.data[(self.data[team_col] == team)]
            for keys in self.LEVELS:
                cell = subset
                for key in keys:
                    cell = cell[cell[key] == bk[key]]
                if len(cell) >= self.min_n:
                    return self._cell(cell)
            return self._cell(subset) if len(subset) else None

        offense = team_cell("posteam", posteam)
        defense = team_cell("defteam", defteam)
        if offense is None or defense is None:
            return {
                "n": 0,
                "sack_rate": 0.0,
                "scramble_rate": 0.0,
                "epa_sack": 0.0,
                "epa_scramble": 0.0,
                "wpa_sack": 0.0,
                "wpa_scramble": 0.0,
                "yards_sack": 0.0,
                "yards_scramble": 0.0,
            }
        # Pair the offense's sack/scramble propensity with the defense's own rate allowed.
        values = {}
        for metric in ("epa", "wpa", "yards"):
            for kind in ("sack", "scramble"):
                a, b = offense[f"{metric}_{kind}"], defense[f"{metric}_{kind}"]
                finite = [x for x in (a, b) if np.isfinite(x)]
                values[f"{metric}_{kind}"] = float(np.mean(finite)) if finite else np.nan
        return {
            "n": min(offense["n"], defense["n"]),
            "sack_rate": (offense["sack_rate"] + defense["sack_rate"]) / 2,
            "scramble_rate": (offense["scramble_rate"] + defense["scramble_rate"]) / 2,
            **values,
        }
