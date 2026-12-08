"""Running scorecard (spec section 15/16.2). One game is ~130 plays: an illustration, not proof."""

from __future__ import annotations

import numpy as np

from gbtool.features.buckets import FAMILIES
from gbtool.replay.state import Outcome, PreSnapState

HONESTY = (
    "One game is about 130 plays and only a handful of explosives. A single-game replay is an "
    "illustration, not proof. Could quality can only be judged in aggregate over many games."
)


class Scorecard:
    def __init__(self):
        self.rows: list[dict] = []

    def update(self, state: PreSnapState, output: dict, outcome: Outcome) -> dict:
        if outcome.family not in FAMILIES:
            row = {"scored": False, "reason": "sack/scramble/unclassified: no family"}
            self.rows.append(row)
            return row
        probs = output["would"]["probs"]
        p_actual = max(probs[outcome.family], 1e-6)
        top_rec = output["could"].get("top")
        row = {
            "scored": True,
            "family": outcome.family,
            "p_actual": p_actual,
            "log_loss": -float(np.log(p_actual)),
            "would_top_hit": output["would"]["top"] == outcome.family,
            "followed_rec": top_rec == outcome.family,
            "label": output["verdict"].get("label"),
            "epa": outcome.epa,
            "explosive": outcome.explosive,
        }
        self.rows.append(row)
        return row

    def summary(self) -> dict:
        r = [x for x in self.rows if x.get("scored")]
        if not r:
            return {"n": 0, "note": HONESTY}
        f = [x for x in r if x["followed_rec"] and x["epa"] is not None]
        nf = [x for x in r if not x["followed_rec"] and x["epa"] is not None]
        gaps = [x for x in r if x["label"] == "Value gap"]
        return {
            "n": len(r),
            "would_top1": float(np.mean([x["would_top_hit"] for x in r])),
            "would_log_loss": float(np.mean([x["log_loss"] for x in r])),
            "value_gap_plays": len(gaps),
            "epa_followed": float(np.mean([x["epa"] for x in f])) if f else None,
            "n_followed": len(f),
            "epa_not_followed": float(np.mean([x["epa"] for x in nf])) if nf else None,
            "n_not_followed": len(nf),
            "note": HONESTY + " Follow vs not-follow is descriptive and subject to selection bias.",
        }
