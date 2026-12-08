"""PreSnapState (decision-time fields only) and the sealed Outcome (spec section 15).

Leakage guard is structural: engine entry points accept ONLY PreSnapState (see require_presnap), and
every outcome field lives only inside SealedOutcome, which unseals only with a LogReceipt proving the
pre-snap output was written to the log first."""

from __future__ import annotations

import functools
import inspect
import math
from dataclasses import dataclass, fields, asdict
from typing import Any

import pandas as pd

from gbtool.features.buckets import bucket_state

# Never allowed on a PreSnapState and never read by engine query functions.
# (shotgun / no_huddle / formation / personnel are known only after the offense lines up: not v1 features.)
FORBIDDEN_COLUMNS = frozenset(
    {
        "play_type",
        "yards_gained",
        "epa",
        "wpa",
        "success",
        "result",
        "air_yards",
        "yards_after_catch",
        "pass_length",
        "pass_location",
        "run_location",
        "run_gap",
        "sack",
        "interception",
        "fumble",
        "fumble_lost",
        "qb_scramble",
        "qb_dropback",
        "penalty",
        "shotgun",
        "no_huddle",
        "desc",
        "touchdown",
        "first_down",
        "complete_pass",
        "incomplete_pass",
        "rush_attempt",
        "pass_attempt",
        "wp_post",
        "home_wp_post",
        "away_wp_post",
        "posteam_score_post",
        "defteam_score_post",
        "score_differential_post",
        "td_team",
        "series_success",
        "play_deleted",
        "family",
        "explosive",
        "formation",
        "personnel",
        "offense_formation",
        "offense_personnel",
    }
)


@dataclass(frozen=True)
class PreSnapState:
    posteam: str
    defteam: str
    qtr: int
    down: int
    ydstogo: int
    yardline_100: int
    game_seconds_remaining: float
    half_seconds_remaining: float
    score_differential: int  # posteam minus defteam
    posteam_timeouts_remaining: int = 3
    defteam_timeouts_remaining: int = 3
    wp: float | None = None  # pre-snap model-based wp (never a betting-derived column)
    home_team: str | None = None
    game_id: str | None = None
    season: int | None = None
    week: int | None = None
    roof: str | None = None
    surface: str | None = None
    temp: float | None = None
    wind: float | None = None
    weather: str | None = None

    def buckets(self, late_q4_seconds: float = 300, end_of_half_seconds: float = 120) -> dict:
        return bucket_state(
            self.down,
            self.ydstogo,
            self.yardline_100,
            self.score_differential,
            self.qtr,
            self.game_seconds_remaining,
            self.half_seconds_remaining,
            late_q4_seconds,
            end_of_half_seconds,
        )

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_row(cls, row: pd.Series) -> "PreSnapState":
        """Build from a play-by-play row, copying ONLY allowed fields."""
        allowed = {f.name for f in fields(cls)}
        assert not (allowed & FORBIDDEN_COLUMNS), "PreSnapState exposes a forbidden column"
        kw: dict[str, Any] = {}
        for name in allowed:
            if name in row.index:
                v = row[name]
                if isinstance(v, float) and math.isnan(v):
                    v = None
                kw[name] = v
        for name in (
            "qtr",
            "down",
            "ydstogo",
            "yardline_100",
            "score_differential",
            "posteam_timeouts_remaining",
            "defteam_timeouts_remaining",
        ):
            if kw.get(name) is not None:
                kw[name] = int(kw[name])
        for name in ("posteam_timeouts_remaining", "defteam_timeouts_remaining"):
            kw[name] = 3 if kw.get(name) is None else kw[name]
        return cls(**kw)


ALLOWED_FIELDS = frozenset(f.name for f in fields(PreSnapState))


def require_presnap(fn):
    """Engine entry points must receive a PreSnapState as their first non-self argument."""
    signature = inspect.signature(fn)

    @functools.wraps(fn)
    def wrapper(*args, **kwargs):
        bound = signature.bind_partial(*args, **kwargs)
        values = list(bound.arguments.items())
        if values and values[0][0] == "self":
            values = values[1:]
        if not values or not isinstance(values[0][1], PreSnapState):
            raise TypeError(f"{fn.__name__} accepts only PreSnapState (no raw rows, no outcome fields)")
        for name, value in values[1:]:
            if isinstance(value, pd.DataFrame):
                raise TypeError(f"{fn.__name__} cannot accept raw data frame argument {name!r}")
        return fn(*args, **kwargs)

    return wrapper


@dataclass(frozen=True)
class Outcome:
    play_type: str | None
    family: str | None
    yards_gained: float | None
    epa: float | None
    wpa: float | None
    success: float | None
    explosive: bool | None
    sack: bool
    interception: bool
    fumble_lost: bool
    penalty: bool
    desc: str | None = None

    @classmethod
    def from_row(cls, row: pd.Series, family: str | None = None, explosive: bool | None = None) -> "Outcome":
        def f(name):
            v = row.get(name)
            return None if v is None or (isinstance(v, float) and math.isnan(v)) else v

        return cls(
            play_type=f("play_type"),
            family=family,
            yards_gained=f("yards_gained"),
            epa=f("epa"),
            wpa=f("wpa"),
            success=f("success"),
            explosive=explosive,
            sack=bool(f("sack") or 0),
            interception=bool(f("interception") or 0),
            fumble_lost=bool(f("fumble_lost") or 0),
            penalty=bool(f("penalty") or 0),
            desc=f("desc"),
        )


@dataclass(frozen=True)
class LogReceipt:
    step_index: int
    log_path: str
    code_hash: str


class SealedOutcome:
    """Holds an Outcome that cannot be read until a LogReceipt for the same step is presented."""

    __slots__ = ("_outcome", "_step")

    def __init__(self, outcome: Outcome, step_index: int):
        self._outcome = outcome
        self._step = step_index

    def reveal(self, receipt: LogReceipt) -> Outcome:
        if not isinstance(receipt, LogReceipt) or receipt.step_index != self._step:
            raise PermissionError("outcome is sealed: write the pre-snap log first and pass its receipt")
        return self._outcome

    def __repr__(self) -> str:
        return f"<SealedOutcome step={self._step}>"
