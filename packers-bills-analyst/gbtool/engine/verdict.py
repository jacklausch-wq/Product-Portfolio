"""WOULD vs COULD verdict (spec section 10)."""

from __future__ import annotations

import numpy as np

from gbtool.engine.matchup import SituationEstimate, apply_overhead

DISCLAIMER = "Public data cannot see personnel, game plan, or film."


def verdict(est: SituationEstimate, would: dict, mix: dict, objective: str, cfg: dict) -> dict:
    fams = [f for f in est.families if f in would["probs"]]
    if not fams or est.n_draws == 0:
        return {"label": "Insufficient data", "flags": [], "disclaimer": DISCLAIMER}
    pw = np.array([would["probs"][f] for f in fams], dtype=float)
    pw = pw / pw.sum()
    pm = np.array([mix[f] for f in fams], dtype=float)
    thr = float(cfg.get("value_gap_epa", 0.05) if objective == "epa" else cfg.get("value_gap_wpa", 0.02))

    def evs(obj):
        pts, drs = zip(*[apply_overhead(est.families[f], est.overhead, obj) for f in fams])
        return np.array(pts), np.column_stack(drs)

    pts, D = evs(objective)
    gap_draws = D @ (pm - pw)
    gap = float(pts @ (pm - pw))
    lo_q = (1 - cfg["bootstrap"]["interval"]) / 2 * 100
    interval = [float(np.percentile(gap_draws, lo_q)), float(np.percentile(gap_draws, 100 - lo_q))]
    p_pos = float((gap_draws > 0).mean())
    top_would, top_rec = fams[int(pw.argmax())], fams[int(pm.argmax())]

    flags = []
    if est.families[top_rec].low_confidence or est.families[top_would].low_confidence:
        flags.append(
            "Low confidence: n_eff below threshold; coarser bucket used "
            f"({est.families[top_rec].level_name} / {est.families[top_would].level_name})."
        )

    other = "wpa" if objective == "epa" else "epa"
    o_pts, _ = evs(other)
    other_gap = float(o_pts @ (pm - pw))

    min_prob = float(cfg.get("value_gap_min_prob", 0.8))
    value_gap = gap >= thr and p_pos >= min_prob
    if value_gap and other_gap <= 0:
        label = "Deliberate tradeoff"
    elif value_gap:
        label = "Value gap"
    elif top_would == top_rec or interval[0] <= 0.0 <= interval[1]:
        label = "Aligned"
    else:
        label = "Low confidence"
        flags.append("The confidence interval does not support a clear recommendation.")
    return {
        "label": label,
        "flags": flags,
        "objective": objective,
        "top_would": top_would,
        "top_recommended": top_rec,
        "ev_would": float(pts @ pw),
        "ev_best_mix": float(pts @ pm),
        "gap": gap,
        "gap_interval": interval,
        "p_gap_positive": p_pos,
        "left_on_table_per_snap": max(gap, 0.0) if label == "Value gap" else 0.0,
        "other_objective_gap": other_gap,
        "disclaimer": DISCLAIMER,
    }
