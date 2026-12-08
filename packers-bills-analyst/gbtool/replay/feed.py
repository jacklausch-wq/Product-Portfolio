"""ReplayPlayFeed + replay runner (spec section 15). Same engine functions the UI calls.

Order per play, enforced structurally:
  1 build PreSnapState from decision-time fields only
  2 engine output (profiles built strictly before the game's date)
  3 write JSONL log line (timestamp + code hash) -> LogReceipt
  4 only then reveal() the sealed outcome with that receipt
  5 score"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Iterator

import pandas as pd

from gbtool.features.buckets import PASS_FAMILIES, assign_family
from gbtool.replay.state import LogReceipt, Outcome, PreSnapState, SealedOutcome


@dataclass
class PlayStep:
    index: int
    pre: PreSnapState
    sealed: SealedOutcome


class ReplayPlayFeed:
    """Iterates one historical game (focus offense plays only by default)."""

    def __init__(self, game_pbp: pd.DataFrame, offense: str | None = None, ex_pass: int = 20, ex_run: int = 10):
        g = game_pbp.copy()
        g = g[g["play_type"].isin(["pass", "run"]) & g["down"].notna()]
        if offense:
            g = g[g["posteam"] == offense]
        sort_cols = [c for c in ("play_id", "game_seconds_remaining") if c in g.columns]
        g = g.sort_values(sort_cols, ascending=[True, False][: len(sort_cols)]) if sort_cols else g
        g["_family"] = assign_family(g)
        self.game = g.reset_index(drop=True)
        self.ex_pass, self.ex_run = ex_pass, ex_run
        self.game_id = str(g["game_id"].iloc[0]) if len(g) else None

    def __len__(self) -> int:
        return len(self.game)

    def step(self, i: int) -> PlayStep:
        row = self.game.iloc[i]
        fam = row["_family"] if isinstance(row["_family"], str) else None
        yds = row.get("yards_gained")
        expl = (
            None
            if fam is None or pd.isna(yds)
            else bool(yds >= (self.ex_pass if fam in PASS_FAMILIES else self.ex_run))
        )
        return PlayStep(i, PreSnapState.from_row(row), SealedOutcome(Outcome.from_row(row, fam, expl), i))

    def __iter__(self) -> Iterator[PlayStep]:
        for i in range(len(self)):
            yield self.step(i)


class ReplayLogger:
    def __init__(self, path: str | Path, code_hash: str, staff_status: str | None = None):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.code_hash, self.staff_status = code_hash, staff_status

    def write(self, step_index: int, state: PreSnapState, output: dict) -> LogReceipt:
        rec = {
            "ts": datetime.now(timezone.utc).isoformat(),
            "step": step_index,
            "code_hash": self.code_hash,
            "staff_status": self.staff_status,
            "state": state.to_dict(),
            "output": output,
        }
        with open(self.path, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(rec, default=str) + "\n")
            fh.flush()
        return LogReceipt(step_index, str(self.path), self.code_hash)


def run_replay(
    feed: ReplayPlayFeed, engine_fn: Callable[[PreSnapState], dict], logger: ReplayLogger, scorer=None
) -> list[dict]:
    """engine_fn: PreSnapState -> JSON-serializable output (e.g. Engine.analyze)."""
    results = []
    for step in feed:
        out = engine_fn(step.pre)
        receipt = logger.write(step.index, step.pre, out)
        outcome = step.sealed.reveal(receipt)
        scored = scorer.update(step.pre, out, outcome) if scorer else None
        results.append({"step": step.index, "output": out, "outcome": outcome, "scored": scored})
    return results
