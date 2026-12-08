"""Staff verification gate (spec 7.9). Every game, always on. No game runs on unverified staff unless
the user explicitly overrides (--allow-unverified); the override is shown on screen and logged."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path

import pandas as pd

from gbtool.coaches.registry import resolve_staff
from gbtool.schedule import GameContext


class Status(str, Enum):
    VERIFIED = "VERIFIED"
    NEEDS_REVIEW = "NEEDS_REVIEW"
    STALE = "STALE"


class StaffGateError(RuntimeError):
    pass


@dataclass
class TeamStaffCheck:
    team: str
    status: Status
    roles: dict
    issues: list[str] = field(default_factory=list)
    stamp: dict | None = None


@dataclass
class GateResult:
    game_id: str
    status: Status
    teams: dict[str, TeamStaffCheck]
    overridden: bool = False

    @property
    def banner(self) -> str | None:
        return "UNVERIFIED STAFF" if self.overridden and self.status != Status.VERIFIED else None

    def to_dict(self) -> dict:
        return {
            "game_id": self.game_id,
            "staff_status": self.status.value,
            "overridden": self.overridden,
            "banner": self.banner,
            "teams": {
                t: {"status": c.status.value, "roles": c.roles, "issues": c.issues, "stamp": c.stamp}
                for t, c in self.teams.items()
            },
        }


def _norm(n) -> str:
    return " ".join(str(n or "").lower().replace(".", "").split())


def load_stamps(path: str | Path) -> list[dict]:
    p = Path(path)
    return json.loads(p.read_text()) if p.exists() and p.read_text().strip() else []


def save_stamp(path: str | Path, stamp: dict) -> None:
    stamps = load_stamps(path)
    stamps.append(stamp)
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(stamps, indent=2, default=str))


def make_stamp(
    ctx: GameContext,
    team: str,
    roles: dict,
    verified_by: str,
    source_url: str,
    source_date: str,
    verified_at: pd.Timestamp | None = None,
) -> dict:
    return {
        "verified_by": verified_by,
        "verified_at": str(verified_at or pd.Timestamp.utcnow()),
        "source_url": source_url,
        "source_date": source_date,
        "game_id": ctx.game_id,
        "team": team,
        "roles": roles,
    }


def _auto_issues(ctx: GameContext, team: str, roles: dict, registry_issues: list[str]) -> list[str]:
    issues = list(registry_issues)
    # head coach vs nflverse schedule fields (completed games only; upcoming use the registry)
    if ctx.mode == "replay":
        sched_hc = ctx.home_coach if team == ctx.home_team else ctx.away_coach
        if sched_hc and roles.get("HC") and _norm(sched_hc) != _norm(roles["HC"]):
            issues.append(f"{team}: registry HC '{roles['HC']}' != schedule HC '{sched_hc}'")
    # each play-caller must be on that team's staff for that week
    staff_people = {_norm(v) for r, v in roles.items() if r in ("HC", "OC", "DC", "STC") and v}
    for pc in ("OFF_PC", "DEF_PC"):
        if roles.get(pc) and _norm(roles[pc]) not in staff_people:
            issues.append(f"{team}: {pc} '{roles[pc]}' is not on the staff for that week")
    return issues


def _stamp_status(
    ctx: GameContext, team: str, roles: dict, stamps: list[dict], today: pd.Timestamp, max_age_days: int
) -> tuple[Status, dict | None, list[str]]:
    mine = [s for s in stamps if s.get("game_id") == ctx.game_id and s.get("team") == team]
    if not mine:
        return Status.NEEDS_REVIEW, None, [f"{team}: no confirmation stamp for {ctx.game_id}"]
    s = max(mine, key=lambda x: str(x.get("verified_at")))
    if {k: v for k, v in (s.get("roles") or {}).items() if v} != {k: v for k, v in roles.items() if v}:
        return Status.NEEDS_REVIEW, s, [f"{team}: registry changed since the stamp was confirmed"]
    try:
        at = pd.Timestamp(s["verified_at"])
        source_date = pd.Timestamp(s["source_date"])
        if at.tzinfo:
            at = at.tz_localize(None)
        if source_date.tzinfo:
            source_date = source_date.tz_localize(None)
    except Exception:
        return Status.NEEDS_REVIEW, s, [f"{team}: confirmation stamp has an invalid date"]
    week_start = ctx.kickoff.normalize() - pd.Timedelta(days=6)
    if source_date.normalize() < week_start:
        return Status.STALE, s, [f"{team}: source date predates the game week"]
    age_days = (today.normalize() - at.normalize()).days
    if age_days < 0:
        return Status.NEEDS_REVIEW, s, [f"{team}: confirmation timestamp is in the future"]
    if age_days > max_age_days:
        return Status.STALE, s, [f"{team}: confirmation older than {max_age_days} days"]
    return Status.VERIFIED, s, []


def verify_game(
    ctx: GameContext,
    staff: pd.DataFrame,
    stamps: list[dict],
    cfg: dict,
    today: pd.Timestamp | None = None,
    allow_unverified: bool = False,
) -> GateResult:
    today = today or pd.Timestamp.utcnow().tz_localize(None)
    max_age = int(cfg["staff_verification"].get("stamp_max_age_days", 7))
    teams: dict[str, TeamStaffCheck] = {}
    for team in (ctx.home_team, ctx.away_team):
        roles, reg_issues = resolve_staff(staff, team, ctx.season, ctx.week)
        issues = _auto_issues(ctx, team, roles, reg_issues)
        if issues:
            teams[team] = TeamStaffCheck(team, Status.NEEDS_REVIEW, roles, issues)
            continue
        st, stamp, why = _stamp_status(ctx, team, roles, stamps, today, max_age)
        teams[team] = TeamStaffCheck(team, st, roles, why, stamp)
    statuses = {c.status for c in teams.values()}
    overall = (
        Status.NEEDS_REVIEW
        if Status.NEEDS_REVIEW in statuses
        else Status.STALE
        if Status.STALE in statuses
        else Status.VERIFIED
    )
    return GateResult(ctx.game_id, overall, teams, overridden=allow_unverified and overall != Status.VERIFIED)


def require_verified(result: GateResult, allow_unverified: bool = False) -> GateResult:
    """Gate behavior: VERIFIED runs. Anything else blocks unless explicitly overridden."""
    if result.status == Status.VERIFIED:
        return result
    if allow_unverified:
        result.overridden = True
        return result
    raise StaffGateError(
        f"staff status {result.status.value} for {result.game_id}; confirm staff or pass "
        f"--allow-unverified. Details: {result.to_dict()['teams']}"
    )
