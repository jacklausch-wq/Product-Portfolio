"""Replay Director (spec 16.2): a small state machine the HTTP control API and the CLI both drive.
It holds the pre-snap read for the CURRENT play, and reveals reality only after the log receipt."""

from __future__ import annotations

from dataclasses import dataclass, field

from gbtool.replay.feed import ReplayLogger, ReplayPlayFeed
from gbtool.replay.scoring import Scorecard


@dataclass
class DirectorState:
    loaded: bool = False
    game_id: str | None = None
    index: int = -1
    playing: bool = False
    seconds_per_play: float = 6.0
    speed: float = 1.0
    hold_seconds: float = 3.0
    auto_pause: list = field(default_factory=lambda: ["value_gap", "explosive", "turnover", "fourth_down", "scoring"])


class ReplayDirector:
    def __init__(self, engine_fn, logger_factory):
        self.engine_fn, self.logger_factory = engine_fn, logger_factory
        self.feed: ReplayPlayFeed | None = None
        self.logger: ReplayLogger | None = None
        self.score = Scorecard()
        self.s = DirectorState()
        self.current: dict | None = None
        self._scored_upto = -1

    def load(self, game_pbp, offense: str, game_id: str) -> dict:
        self.feed = ReplayPlayFeed(game_pbp, offense)
        if len(self.feed) == 0:
            raise ValueError(f"no eligible offensive plays found for {game_id} and {offense}")
        self.logger = self.logger_factory(game_id)
        self.score = Scorecard()
        self.s = DirectorState(loaded=True, game_id=game_id)
        self.current, self._scored_upto = None, -1
        return self.state()

    def seek(self, index: int) -> dict:
        if self.feed is None or self.logger is None:
            raise RuntimeError("load a game first")
        self.s.index = max(0, min(index, len(self.feed) - 1))
        step = self.feed.step(self.s.index)
        out = self.engine_fn(step.pre)
        receipt = self.logger.write(step.index, step.pre, out)  # log BEFORE reveal
        outcome = step.sealed.reveal(receipt)
        if self.s.index > self._scored_upto:  # score each play once
            self.score.update(step.pre, out, outcome)
            self._scored_upto = self.s.index
        self.current = {"pre_snap": out, "reveal": outcome.__dict__, "index": self.s.index}
        return self.state()

    def step(self, delta: int = 1) -> dict:
        return self.seek((self.s.index if self.s.index >= 0 else -1) + delta)

    def play(self) -> dict:
        self.s.playing = True
        return self.state()

    def pause(self) -> dict:
        self.s.playing = False
        return self.state()

    def set_pace(
        self, seconds_per_play: float | None = None, speed: float | None = None, hold_seconds: float | None = None
    ) -> dict:
        if seconds_per_play is not None:
            self.s.seconds_per_play = min(max(seconds_per_play, 4.0), 10.0)
        if speed is not None:
            self.s.speed = max(speed, 0.1)
        if hold_seconds is not None:
            self.s.hold_seconds = max(hold_seconds, 0.0)
        return self.state()

    def should_auto_pause(self) -> bool:
        if not self.current:
            return False
        rv, out = self.current["reveal"], self.current["pre_snap"]
        reasons = {
            "explosive": bool(rv.get("explosive")),
            "turnover": bool(rv.get("interception") or rv.get("fumble_lost")),
            "value_gap": out["verdict"].get("label") == "Value gap",
            "fourth_down": out["state"]["down"] == 4,
        }
        return any(reasons.get(r, False) for r in self.s.auto_pause)

    def state(self) -> dict:
        n = len(self.feed) if self.feed else 0
        return {**self.s.__dict__, "n_plays": n, "current": self.current, "scorecard": self.score.summary()}
