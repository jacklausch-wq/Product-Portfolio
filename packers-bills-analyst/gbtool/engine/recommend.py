"""Recommendation output per family (spec 7.7) and objective switching (spec 7.6)."""

from __future__ import annotations

import numpy as np

from gbtool.features.buckets import PASS_FAMILIES
from gbtool.engine.matchup import SituationEstimate, apply_overhead
from gbtool.replay.state import PreSnapState


def objective_for(state: PreSnapState, cfg: dict, bucket: dict | None = None) -> str:
    """EPA by default; WPA when late in Q4 or win probability is outside the configured band."""
    o = cfg["objective"]
    bk = bucket or state.buckets(cfg["thresholds"]["late_q4_seconds"], cfg["thresholds"]["end_of_half_seconds"])
    if o.get("wpa_on_late_q4", True) and bk["clock"] == "late_Q4":
        return "wpa"
    if state.wp is not None and (state.wp < o["wpa_switch_wp_low"] or state.wp > o["wpa_switch_wp_high"]):
        return "wpa"
    return "epa"


def recommend(est: SituationEstimate, objective: str, cfg: dict, temper: float = 1.0) -> dict:
    fams = list(est.families)
    if not fams:
        return {"objective": objective, "families": [], "mix": {}, "top": None, "skipped": est.skipped}
    lo_q = (1 - cfg["bootstrap"]["interval"]) / 2 * 100
    hi_q = 100 - lo_q
    pts, drs = [], []
    for f in fams:
        p, d = apply_overhead(est.families[f], est.overhead, objective)
        pts.append(p)
        drs.append(d)
    B = est.n_draws
    if B > 0:
        D = np.column_stack(drs)
        p_best = np.bincount(D.argmax(axis=1), minlength=len(fams)) / B
    else:
        D = None
        p_best = np.zeros(len(fams))
        p_best[int(np.argmax(pts))] = 1.0
    mixw = p_best**temper
    mix = mixw / mixw.sum()
    rows = []
    for i, f in enumerate(fams):
        fe = est.families[f]
        expected_yards = float(fe.point["yards_gained"])
        if f in PASS_FAMILIES:
            sack_yards = overhead_value(est.overhead, "yards_sack")
            scramble_yards = overhead_value(est.overhead, "yards_scramble")
            expected_yards = (
                (1 - est.overhead["sack_rate"] - est.overhead["scramble_rate"]) * expected_yards
                + est.overhead["sack_rate"] * sack_yards
                + est.overhead["scramble_rate"] * scramble_yards
            )
        row = {
            "family": f,
            "ev": float(pts[i]),
            "objective": objective,
            "ev_epa": float(apply_overhead(fe, est.overhead, "epa")[0]),
            "ev_wpa": float(apply_overhead(fe, est.overhead, "wpa")[0]),
            "success_rate": fe.point["success"],
            "success_interval": (
                [
                    float(np.percentile(fe.draws["success"], lo_q)),
                    float(np.percentile(fe.draws["success"], hi_q)),
                ]
                if fe.draws.get("success") is not None and len(fe.draws["success"])
                else [float(fe.point["success"]), float(fe.point["success"])]
            ),
            "explosive_rate": fe.point["explosive"],
            "turnover_rate": fe.point["interception"] + fe.point["fumble_lost"],
            "mean_yards": expected_yards,
            "expected_yards": expected_yards,
            "n_eff_off": fe.n_eff_off,
            "n_eff_def": fe.n_eff_def,
            "bucket_level": fe.level_name,
            "low_confidence": fe.low_confidence,
            "p_best": float(p_best[i]),
            "mix": float(mix[i]),
            "adjustments": fe.adjustments,
            "style_adjustment": fe.style_delta,
            "base_success_rate": float(np.clip(
                fe.point["success"] - fe.style_delta.get("success", 0.0), 0.0, 1.0
            )),
        }
        if D is not None:
            row["interval"] = [float(np.percentile(D[:, i], lo_q)), float(np.percentile(D[:, i], hi_q))]
        base_epa = float(apply_overhead(fe, est.overhead, "epa")[0])
        if f in PASS_FAMILIES:
            base_epa -= (1 - est.overhead["sack_rate"] - est.overhead["scramble_rate"]) * fe.style_delta.get("epa", 0.0)
        else:
            base_epa -= fe.style_delta.get("epa", 0.0)
        row["base_ev_epa"] = base_epa
        rows.append(row)
    rows.sort(key=lambda r: -r["ev"])
    return {
        "objective": objective,
        "families": rows,
        "mix": {f: float(m) for f, m in zip(fams, mix)},
        "top": rows[0]["family"],
        "skipped": est.skipped,
        "n_draws": B,
        "defense_style": est.defense_style,
        "note": "Recommended based on history. Efficiency drops as frequency rises and defenses adjust.",
    }


def overhead_value(overhead: dict, key: str) -> float:
    value = overhead.get(key, 0.0)
    return float(value) if np.isfinite(value) else 0.0
