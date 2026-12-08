"""Explosive Opportunity Rating (spec 11), reported with probability interval and sample support."""

from __future__ import annotations

import numpy as np
import pandas as pd



class EORModel:
    def __init__(self, plays: pd.DataFrame, cfg: dict, cost_weight: float = 1.0):
        self.cost_weight = float(cost_weight)
        self.min_neff = float(cfg["thresholds"]["low_confidence_neff"])

    def score(self, estimate) -> dict:
        rows = []
        for family, family_estimate in estimate.families.items():
            p_exp = float(family_estimate.point.get("explosive", 0.0))
            exp_draws = family_estimate.draws.get("explosive")
            if exp_draws is None:
                exp_draws = np.asarray([p_exp])
            else:
                exp_draws = np.asarray(exp_draws, dtype=float)
            # The matchup estimate shrinks p(exp). Aggregate EPA and turnover rates provide a
            # conservative, explicitly labelled proxy until dedicated failure-mode bootstraps exist.
            upside = max(float(family_estimate.point.get("epa", 0.0)), 0.0)
            turnover = max(
                float(family_estimate.point.get("interception", 0.0) + family_estimate.point.get("fumble_lost", 0.0)),
                0.0,
            )
            failure_cost = max(-float(family_estimate.point.get("epa", 0.0)), 0.0) + turnover
            raw = p_exp * upside - self.cost_weight * failure_cost
            raw_draws = exp_draws * upside - self.cost_weight * failure_cost
            lo, hi = np.percentile(raw_draws, [10, 90])
            n_eff = min(family_estimate.n_eff_off, family_estimate.n_eff_def)
            low_confidence = n_eff < self.min_neff
            rows.append(
                {
                    "family": family,
                    "p_explosive": p_exp,
                    "p_explosive_interval": [float(np.percentile(exp_draws, 10)), float(np.percentile(exp_draws, 90))],
                    "upside_epa_proxy": upside,
                    "failure_cost_proxy": failure_cost,
                    "raw_score": raw,
                    "eor": raw,
                    "eor_interval": [float(lo), float(hi)],
                    "n_eff": n_eff,
                    "low_confidence": bool(low_confidence),
                    "display_state": "muted" if low_confidence else "active",
                }
            )
        rows.sort(key=lambda row: -row["eor"])
        # Scale only within this selected offense-vs-defense matchup. No league percentile is used.
        values = np.asarray([row["eor"] for row in rows], dtype=float)
        low, high = (float(values.min()), float(values.max())) if len(values) else (0.0, 0.0)
        for row in rows:
            score = 50.0 if high == low else 100.0 * (row["eor"] - low) / (high - low)
            row["matchup_rating"] = score
            row["band"] = "Low" if score < 40 else "Moderate" if score < 70 else "High" if score < 90 else "Elite"
            row["eor"] = score
        top = rows[0] if rows else None
        return {
            "families": rows,
            "explosive_window": ({"family": top["family"], "band": top["band"], "eor": top["eor"]} if top else None),
            "definition": "Explosive: at least 20 yards on a pass or 10 yards on a run.",
            "reference_cells": 0,
            "note": "Rating is scaled across the five team-specific options in this matchup; it is not a league percentile or forecast.",
        }
