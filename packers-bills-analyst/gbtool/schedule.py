"""Game selector and as-of cutoff (spec section 5.1). Team-agnostic: nothing hard-coded to GB/BUF."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime

import pandas as pd

from gbtool.teams import normalize_team


class LeakageError(AssertionError):
    pass


@dataclass(frozen=True)
class GameContext:
    game_id: str
    focus_team: str
    opponent: str
    home_team: str
    away_team: str
    season: int
    week: int
    venue: str  # home | away | neutral (relative to focus_team)
    roof: str | None
    surface: str | None
    temp: float | None
    wind: float | None
    kickoff: pd.Timestamp  # as-of cutoff: all training data strictly before this date
    mode: str  # replay | pregame | future | hypothetical
    banner: str | None = None
    home_coach: str | None = None
    away_coach: str | None = None
    extra: dict = field(default_factory=dict)

    @property
    def as_of(self) -> pd.Timestamp:
        return self.kickoff.normalize()


def _kickoff(row: pd.Series) -> pd.Timestamp:
    day = pd.to_datetime(row["gameday"])
    t = row.get("gametime")
    if isinstance(t, str) and ":" in t:
        h, m = t.split(":")[:2]
        return day + pd.Timedelta(hours=int(h), minutes=int(m))
    return day


def _num(v):
    return None if v is None or (isinstance(v, float) and pd.isna(v)) else float(v)


class GameSelector:
    def __init__(self, schedules: pd.DataFrame, today: pd.Timestamp | None = None):
        s = schedules.copy()
        s["gameday"] = pd.to_datetime(s["gameday"])
        self.s = s.sort_values(["gameday", "game_id"]).reset_index(drop=True)
        self.today = pd.Timestamp(today) if today is not None else pd.Timestamp(datetime.utcnow().date())

    def _played(self, row) -> bool:
        return pd.notna(row.get("home_score")) and pd.notna(row.get("away_score"))

    def team_schedule(self, team: str, season: int) -> pd.DataFrame:
        t = normalize_team(team)
        m = (self.s.season == season) & ((self.s.home_team == t) | (self.s.away_team == t))
        return self.s[m].copy()

    def next_game(self, team: str, season: int) -> str | None:
        for _, r in self.team_schedule(team, season).iterrows():
            if not self._played(r):
                return r["game_id"]
        return None

    def context_for(self, game_id: str, focus_team: str) -> GameContext:
        r = self.s[self.s.game_id == game_id]
        if r.empty:
            raise KeyError(game_id)
        r = r.iloc[0]
        t = normalize_team(focus_team)
        if t not in (r["home_team"], r["away_team"]):
            raise ValueError(f"{t} does not play in {game_id}")
        neutral = str(r.get("location", "")).lower() == "neutral"
        venue = "neutral" if neutral else ("home" if r["home_team"] == t else "away")
        played = self._played(r)
        nxt = self.next_game(t, int(r["season"]))
        banner = None
        if played:
            mode = "replay"
        elif game_id == nxt:
            mode = "pregame"
        else:
            mode = "future"
            sched = self.team_schedule(t, int(r["season"]))
            last_done = sched[[self._played(x) for _, x in sched.iterrows()]]["week"].max()
            n_left = int(
                (sched["week"] < r["week"]).sum() - (sched["week"] <= (last_done if pd.notna(last_done) else 0)).sum()
            )
            banner = (
                f"Data through week {int(last_done) if pd.notna(last_done) else 0}; "
                f"{max(n_left, 0)} games not yet played before this one. Intervals are wider."
            )
        return GameContext(
            game_id=game_id,
            focus_team=t,
            opponent=r["away_team"] if r["home_team"] == t else r["home_team"],
            home_team=r["home_team"],
            away_team=r["away_team"],
            season=int(r["season"]),
            week=int(r["week"]),
            venue=venue,
            roof=r.get("roof"),
            surface=r.get("surface"),
            temp=_num(r.get("temp")),
            wind=_num(r.get("wind")),
            kickoff=_kickoff(r),
            mode=mode,
            banner=banner,
            home_coach=r.get("home_coach"),
            away_coach=r.get("away_coach"),
        )

    def hypothetical(
        self,
        team_a: str,
        team_b: str,
        venue_team: str,
        season: int,
        week: int,
        roof: str = "outdoors",
        surface: str = "grass",
        kickoff: str | None = None,
    ) -> GameContext:
        """Hypothetical matchup of any two teams. as_of defaults to start of the given week."""
        a, b, v = normalize_team(team_a), normalize_team(team_b), normalize_team(venue_team)
        if a == b:
            raise ValueError("a hypothetical matchup requires two different teams")
        if v not in (a, b):
            raise ValueError("venue_team must be one of the two matchup teams")
        home, away = (v, b if v == a else a)
        ko = (
            pd.Timestamp(kickoff)
            if kickoff
            else self.s[(self.s.season == season) & (self.s.week == week)]["gameday"].min()
        )
        if pd.isna(ko):
            ko = self.today
        return GameContext(
            game_id=f"HYPO_{season}_{week}_{a}_{b}",
            focus_team=a,
            opponent=b,
            home_team=home,
            away_team=away,
            season=season,
            week=week,
            venue="home" if v == a else "away",
            roof=roof,
            surface=surface,
            temp=None,
            wind=None,
            kickoff=ko,
            mode="hypothetical",
            banner="Hypothetical matchup. All data strictly before the as-of date.",
        )


def assert_as_of(train: pd.DataFrame, ctx_or_date, date_col: str = "game_date") -> None:
    """Structural leakage guard: every training row must be strictly before the kickoff DATE."""
    cutoff = ctx_or_date.as_of if isinstance(ctx_or_date, GameContext) else pd.Timestamp(ctx_or_date).normalize()
    if len(train) == 0:
        return
    latest = pd.to_datetime(train[date_col]).max()
    if latest >= cutoff:
        raise LeakageError(f"training data includes {latest.date()} which is not before as-of {cutoff.date()}")


def filter_as_of(df: pd.DataFrame, ctx_or_date, date_col: str = "game_date") -> pd.DataFrame:
    cutoff = ctx_or_date.as_of if isinstance(ctx_or_date, GameContext) else pd.Timestamp(ctx_or_date).normalize()
    out = df[pd.to_datetime(df[date_col]) < cutoff].copy()
    assert_as_of(out, cutoff, date_col)
    return out
