"""Coach registry (spec 7.8). nflverse has only the head coach per game, so coordinators and
play-callers live in coaches/staff.csv, built once at development time by the coding agent from public
sources (source_url + verified columns) and reviewed by the user."""

from __future__ import annotations

from pathlib import Path

import pandas as pd

ROLES = ["HC", "OC", "DC", "STC", "OFF_PC", "DEF_PC"]
STAFF_COLS = ["team", "season", "role", "person", "start_week", "end_week", "play_caller", "source_url", "verified"]
LAST_WEEK = 22


def _truthy(v) -> bool:
    return str(v).strip().lower() in ("1", "true", "yes", "y", "t")


def load_staff(path: str | Path) -> pd.DataFrame:
    df = pd.read_csv(path, dtype=str).fillna("") if Path(path).exists() else pd.DataFrame(columns=STAFF_COLS)
    for c in STAFF_COLS:
        if c not in df.columns:
            df[c] = ""
    df = df[STAFF_COLS].copy()
    df["season"] = pd.to_numeric(df["season"], errors="coerce").astype("Int64")
    df["start_week"] = pd.to_numeric(df["start_week"], errors="coerce").fillna(1).astype(int)
    df["end_week"] = pd.to_numeric(df["end_week"], errors="coerce").fillna(LAST_WEEK).astype(int)
    df["play_caller"] = df["play_caller"].map(_truthy)
    df["verified"] = df["verified"].map(_truthy)
    return df


def rows_for(staff: pd.DataFrame, team: str, season: int, week: int) -> pd.DataFrame:
    m = (
        (staff["team"] == team)
        & (staff["season"] == season)
        & (staff["start_week"] <= week)
        & (staff["end_week"] >= week)
    )
    return staff[m]


def resolve_staff(staff: pd.DataFrame, team: str, season: int, week: int) -> tuple[dict, list[str]]:
    """Returns ({role: person|None}, issues). Issues: overlaps and missing roles.

    Offensive play-caller: explicit OFF_PC row, else the HC if his row has play_caller=True
    (HC overrides the titled coordinator), else the OC. Defensive: explicit DEF_PC, else DC."""
    rows = rows_for(staff, team, season, week)
    issues: list[str] = []
    roles: dict[str, str | None] = {}
    for r in ROLES:
        people = sorted(set(rows[rows["role"] == r]["person"]))
        if len(people) > 1:
            issues.append(f"{team} {season} wk{week}: overlap in {r}: {people}")
        roles[r] = people[0] if people else None
    hc_row = rows[(rows["role"] == "HC")]
    if roles["OFF_PC"] is None:
        if roles["HC"] and bool(hc_row["play_caller"].any()):
            roles["OFF_PC"] = roles["HC"]
        elif roles["OC"]:
            roles["OFF_PC"] = roles["OC"]
    if roles["DEF_PC"] is None and roles["DC"]:
        roles["DEF_PC"] = roles["DC"]
    for r in ("HC", "OC", "DC", "STC", "OFF_PC", "DEF_PC"):
        if roles[r] is None:
            issues.append(f"{team} {season} wk{week}: missing {r}")
    return roles, issues


def missing_rows_report(
    staff: pd.DataFrame, teams: list[str], season: int, week: int, season_weeks: range = range(1, 19)
) -> list[str]:
    """Missing-rows report for a selected game: missing roles for the game's week plus gaps/overlaps
    anywhere in the season's regular weeks (mid-season handoffs must be recorded by week range)."""
    out: list[str] = []
    for t in teams:
        _, issues = resolve_staff(staff, t, season, week)
        out += issues
        for r in ("HC", "OC", "DC", "STC"):
            for w in season_weeks:
                rr = rows_for(staff, t, season, w)
                n = len(set(rr[rr["role"] == r]["person"]))
                if n == 0:
                    out.append(f"{t} {season}: {r} has no row for week {w}")
                    break
        unver = staff[(staff["team"] == t) & (staff["season"] == season) & (~staff["verified"])]
        if len(unver):
            out.append(f"{t} {season}: {len(unver)} registry rows not marked verified")
    return out
