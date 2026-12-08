"""League-learned, conservatively shrunk environment effects (spec 8.1-8.2).

This first version estimates marginal differences by family and shrinks small cells toward zero. It
does not infer unreported injuries or pretend that marginal effects are causal.
"""

from __future__ import annotations

import numpy as np
import pandas as pd


def _category(col: str, value):
    if value is None or pd.isna(value):
        return None
    x = str(value).strip().lower()
    if not x or x in ("nan", "none", "unknown"):
        return None
    if col == "temp":
        try:
            n = float(value)
        except (ValueError, TypeError):
            return None
        return "freezing" if n <= 32 else "cold" if n <= 50 else "mild" if n <= 70 else "hot"
    if col == "wind":
        try:
            n = float(value)
        except (ValueError, TypeError):
            return None
        return "calm" if n <= 5 else "breezy" if n <= 15 else "windy"
    return x


class ContextAdjuster:
    FEATURES = ("home", "roof", "surface", "wind", "temp")

    def __init__(self, plays: pd.DataFrame, prior_strength: float = 80.0):
        self.prior_strength = float(prior_strength)
        self.effects: dict = {}
        df = plays.copy()
        if "home_team" in df:
            df["_ctx_home"] = (df["posteam"] == df["home_team"]).astype(str)
        else:
            df["_ctx_home"] = None
        for feature in self.FEATURES:
            col = "_ctx_home" if feature == "home" else feature
            if col not in df:
                df[col] = None
            df[f"_ctx_{feature}"] = df[col].map(lambda value: _category(feature, value))
        weights = pd.to_numeric(df["w_off"], errors="coerce") if "w_off" in df else pd.Series(1.0, index=df.index)
        df["_ctx_w"] = weights.fillna(0.0).clip(lower=0.0)
        for family, group in df.groupby("family", observed=True):
            self.effects[family] = {}
            for metric in ("epa", "wpa", "success", "explosive", "yards_gained"):
                if metric not in group:
                    continue
                y = pd.to_numeric(group[metric], errors="coerce")
                valid = y.notna() & (group["_ctx_w"] > 0)
                if not valid.any():
                    continue
                base = float(np.average(y[valid], weights=group.loc[valid, "_ctx_w"]))
                for feature in self.FEATURES:
                    column = f"_ctx_{feature}"
                    self.effects[family].setdefault(feature, {})
                    mask = valid & group[column].notna()
                    z = group.loc[mask, [column, "_ctx_w"]].copy()
                    z["y"] = y[mask]
                    for value, cell in z.groupby(column, observed=True):
                        cell_w = cell["_ctx_w"].to_numpy(float)
                        sw, sw2 = cell_w.sum(), np.square(cell_w).sum()
                        n_eff = sw * sw / sw2 if sw2 else 0.0
                        raw = float(np.average(cell["y"], weights=cell_w) - base)
                        delta = raw * n_eff / (n_eff + self.prior_strength)
                        self.effects[family][feature][value] = {"delta": delta, "raw": raw, "n_eff": n_eff}

    @staticmethod
    def _state_values(state, home_team: str | None = None) -> dict:
        home_team = home_team or state.home_team
        return {
            "home": str(state.posteam == home_team) if home_team else None,
            "roof": _category("roof", state.roof),
            "surface": _category("surface", state.surface),
            "wind": _category("wind", state.wind),
            "temp": _category("temp", state.temp),
        }

    def apply(self, estimate, state, home_team: str | None = None) -> list[dict]:
        items = []
        values = self._state_values(state, home_team)
        for family, family_estimate in estimate.families.items():
            family_items = []
            for feature, value in values.items():
                if value is None:
                    continue
                effect = self.effects.get(family, {}).get(feature, {}).get(value)
                if not effect:
                    continue
                for metric in ("epa", "wpa", "success", "explosive", "yards_gained"):
                    if metric not in family_estimate.point:
                        continue
                    old = float(family_estimate.point[metric])
                    delta = float(effect["delta"])
                    new = old + delta
                    if metric in ("success", "explosive"):
                        new = float(np.clip(new, 0.0, 1.0))
                    family_estimate.point[metric] = new
                    if metric in family_estimate.draws:
                        family_estimate.draws[metric] += delta
                        if metric in ("success", "explosive"):
                            family_estimate.draws[metric] = np.clip(family_estimate.draws[metric], 0.0, 1.0)
                    item = {
                        "family": family,
                        "feature": feature,
                        "value": value,
                        "metric": metric,
                        "raw_delta": effect["raw"],
                        "applied_delta": delta,
                        "n_eff": effect["n_eff"],
                        "raw_value": old,
                        "adjusted_value": new,
                    }
                    family_items.append(item)
                    items.append(item)
            family_estimate.adjustments.extend(family_items)
        if not items:
            items.append({"status": "no matching historical context cell; no adjustment applied"})
        return items
