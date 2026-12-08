"""Historical game-level matchup estimates from regular-season nflverse play-by-play.

Each estimate blends the selected team's per-game history with the opponent's corresponding
defensive allowance. The displayed 10th–90th ranges resample historical games; this is a
transparent matchup summary, not a full-game simulation or a promise about a future result.
"""

from __future__ import annotations

import math

import numpy as np
import pandas as pd

from gbtool.teams import normalize_team

SCRIMMAGE = {"pass", "run", "qb_kneel", "qb_spike", "no_play"}
RETURN_PLAYS = {"kickoff", "punt"}


def _numeric(df: pd.DataFrame, column: str) -> pd.Series:
    if column not in df:
        return pd.Series(0.0, index=df.index)
    return pd.to_numeric(df[column], errors="coerce").fillna(0.0)


def team_game_table(pbp: pd.DataFrame, as_of) -> pd.DataFrame:
    """One row per team-game with offense, defense, penalty and return totals."""
    required = {"game_id", "game_date", "posteam", "defteam", "play_type", "fixed_drive"}
    missing = required - set(pbp.columns)
    if missing:
        raise ValueError(f"play-by-play is missing game-summary columns: {sorted(missing)}")
    d = pbp.copy()
    d["game_date"] = pd.to_datetime(d["game_date"], errors="coerce")
    cutoff = pd.Timestamp(as_of).tz_localize(None) if pd.Timestamp(as_of).tzinfo else pd.Timestamp(as_of)
    d = d[d["game_date"].notna() & (d["game_date"] < cutoff)].copy()
    # Keep completed regular-season games; playoff rows do not represent the usual game context.
    week = pd.to_numeric(d.get("week", pd.Series(index=d.index, dtype=float)), errors="coerce")
    d = d[week.between(1, 18)].copy()
    if d.empty:
        return pd.DataFrame()

    d["_pass_yards"] = np.where(d["play_type"].eq("pass"), _numeric(d, "passing_yards"), 0.0)
    d["_rush_yards"] = np.where(d["play_type"].eq("run"), _numeric(d, "yards_gained"), 0.0)
    d["_turnovers"] = _numeric(d, "interception") + _numeric(d, "fumble_lost")
    d["_sacks"] = _numeric(d, "sack")
    d["_drive_play"] = d["play_type"].isin(SCRIMMAGE) & d["fixed_drive"].notna()

    off = d[d["posteam"].notna()].copy()
    off_groups = off.groupby(["game_id", "posteam"], sort=False)
    offense = off_groups.agg(
        pass_yards=("_pass_yards", "sum"),
        rush_yards=("_rush_yards", "sum"),
        turnovers_lost=("_turnovers", "sum"),
        sacks_allowed=("_sacks", "sum"),
    ).reset_index().rename(columns={"posteam": "team"})
    drives_off = (
        off[off["_drive_play"]]
        .groupby(["game_id", "posteam"], sort=False)["fixed_drive"]
        .nunique()
        .rename("possessions")
        .reset_index()
        .rename(columns={"posteam": "team"})
    )
    offense = offense.merge(drives_off, on=["game_id", "team"], how="left")

    defense = off[off["defteam"].notna()].groupby(["game_id", "defteam"], sort=False).agg(
        pass_yards_allowed=("_pass_yards", "sum"),
        rush_yards_allowed=("_rush_yards", "sum"),
        turnovers_forced=("_turnovers", "sum"),
        sacks_created=("_sacks", "sum"),
    ).reset_index().rename(columns={"defteam": "team"})
    drives_def = (
        off[off["_drive_play"] & off["defteam"].notna()]
        .groupby(["game_id", "defteam"], sort=False)["fixed_drive"]
        .nunique()
        .rename("possessions_allowed")
        .reset_index()
        .rename(columns={"defteam": "team"})
    )
    defense = defense.merge(drives_def, on=["game_id", "team"], how="left")

    team_games = offense.merge(defense, on=["game_id", "team"], how="inner")
    meta_cols = [c for c in ("game_date", "season") if c in d]
    if meta_cols:
        meta = d.groupby("game_id", sort=False)[meta_cols].first().reset_index()
        team_games = team_games.merge(meta, on="game_id", how="left")
    flag = d[(_numeric(d, "penalty") > 0) & d["penalty_team"].notna()].copy()
    penalties = flag.groupby(["game_id", "penalty_team"], sort=False).size().rename("penalties").reset_index()
    team_games = team_games.merge(
        penalties.rename(columns={"penalty_team": "team"}), on=["game_id", "team"], how="left"
    )
    team_games["penalties"] = team_games["penalties"].fillna(0.0)

    returns = d[d["play_type"].isin(RETURN_PLAYS) & d["return_team"].notna()].copy()
    returns["_return_yards"] = _numeric(returns, "return_yards")
    return_totals = (
        returns.groupby(["game_id", "return_team"], sort=False)["_return_yards"]
        .sum()
        .rename("return_yards")
        .reset_index()
        .rename(columns={"return_team": "team"})
    )
    team_games = team_games.merge(return_totals, on=["game_id", "team"], how="left")
    team_games["return_yards"] = team_games["return_yards"].fillna(0.0)
    opponents = {}
    for game_id, group in team_games.groupby("game_id", sort=False):
        teams = group["team"].dropna().unique().tolist()
        if len(teams) == 2:
            opponents[(game_id, teams[0])] = teams[1]
            opponents[(game_id, teams[1])] = teams[0]
    return_map = team_games.set_index(["game_id", "team"])["return_yards"].to_dict()
    team_games["return_yards_allowed"] = [
        return_map.get((g, opponents.get((g, t))), 0.0) for g, t in zip(team_games.game_id, team_games.team)
    ]
    return team_games


def _finite(v):
    return float(v) if v is not None and math.isfinite(float(v)) else None


def _matchup_estimate(own: pd.Series, opponent: pd.Series | None = None, seed: int = 7) -> dict:
    own = pd.to_numeric(own, errors="coerce").dropna().astype(float)
    if own.empty:
        return {"estimate": None, "low": None, "high": None, "own_average": None, "opponent_average": None,
                "own_games": 0, "opponent_games": 0}
    own_mean = float(own.mean())
    opponent_mean = None
    if opponent is not None:
        opponent = pd.to_numeric(opponent, errors="coerce").dropna().astype(float)
    if opponent is None or opponent.empty:
        point = own_mean
        rng = np.random.default_rng(seed)
        draws = rng.choice(own.to_numpy(), size=5000, replace=True)
        n_opp = 0
    else:
        opponent_mean = float(opponent.mean())
        point = (own_mean + opponent_mean) / 2
        rng = np.random.default_rng(seed)
        a = rng.choice(own.to_numpy(), size=5000, replace=True)
        b = rng.choice(opponent.to_numpy(), size=5000, replace=True)
        draws = (a + b) / 2
        n_opp = len(opponent)
    low, high = np.percentile(draws, [10, 90])
    return {
        "estimate": _finite(point), "low": _finite(low), "high": _finite(high),
        "own_average": _finite(own_mean), "opponent_average": _finite(opponent_mean),
        "own_games": int(len(own)), "opponent_games": int(n_opp),
    }


def game_outlook(
    pbp: pd.DataFrame,
    home_team: str,
    away_team: str,
    as_of,
    prepared_games: pd.DataFrame | None = None,
    season: int | None = None,
) -> dict:
    """Historical matchup ranges for both teams. Inputs are sanitized aliases or NFL abbreviations."""
    home, away = normalize_team(home_team), normalize_team(away_team)
    if home == away:
        raise ValueError("choose two different teams")
    games = prepared_games if prepared_games is not None else team_game_table(pbp, as_of)
    if season is not None and "season" in games:
        games = games[pd.to_numeric(games["season"], errors="coerce") == int(season)].copy()
    if games.empty:
        label = f" in {season}" if season is not None else ""
        raise ValueError(f"no completed regular-season games{label} exist before this game's data cutoff")
    history = {team: games[games.team == team] for team in (home, away)}
    if history[home].empty or history[away].empty:
        raise ValueError("not enough historical games for both selected teams")

    metrics = [
        ("possessions", "possessions", "possessions_allowed"),
        ("passing_yards", "pass_yards", "pass_yards_allowed"),
        ("rushing_yards", "rush_yards", "rush_yards_allowed"),
        ("turnovers", "turnovers_lost", "turnovers_forced"),
        ("sacks_taken", "sacks_allowed", "sacks_created"),
        ("return_yards", "return_yards", "return_yards_allowed"),
    ]
    output = {}
    for team, opponent in ((home, away), (away, home)):
        own, opp = history[team], history[opponent]
        items = {}
        for index, (label, own_col, defense_col) in enumerate(metrics):
            items[label] = _matchup_estimate(own[own_col], opp[defense_col], seed=41 + index)
        # Penalty counts are all flags charged to the selected team, offense and defense combined.
        items["penalties"] = _matchup_estimate(own["penalties"], seed=67)
        output[team] = {"metrics": items, "team_games": int(len(own)), "opponent_games": int(len(opp))}
    return {
        "home_team": home, "away_team": away,
        "data_cutoff": str(pd.Timestamp(as_of).date()),
        "data_through": str(pd.to_datetime(games["game_date"], errors="coerce").max().date()) if "game_date" in games else None,
        "season": int(season) if season is not None else None,
        "seasons": [int(season)] if season is not None else sorted(int(x) for x in pd.to_numeric(games.get("season", pd.Series(dtype=float)), errors="coerce").dropna().unique()),
        "method": f"Uses {season} regular-season games before the selected game's cutoff only. Offense per-game history is blended equally with the opponent's corresponding defense-allowed/forced rate. Ranges resample games from that season (10th–90th percentile). Penalties use the team's own total flags per game.",
        "teams": output,
    }


def field_goal_estimate(
    pbp: pd.DataFrame, team: str, opponent: str, yardline_100: float, as_of, kick_distance: int | None = None
) -> dict:
    """Distance-bucket make estimate with shrunk team accuracy and opponent block rate."""
    team, opponent = normalize_team(team), normalize_team(opponent)
    if team == opponent:
        raise ValueError("offense and opposing defense must be different teams")
    y100 = float(yardline_100)
    if not 0 <= y100 <= 100:
        raise ValueError("yardline_100 must be between 0 and 100")
    distance = int(kick_distance) if kick_distance is not None else int(math.ceil(y100 + 17))
    if not 17 <= distance <= 75:
        raise ValueError("estimated field-goal distance must be between 17 and 75 yards")
    if distance < 30:
        low, high = 0, 29
    elif distance < 40:
        low, high = 30, 39
    elif distance < 50:
        low, high = 40, 49
    elif distance < 55:
        low, high = 50, 54
    elif distance < 60:
        low, high = 55, 59
    else:
        low, high = 60, 75
    d = pbp.copy()
    d["game_date"] = pd.to_datetime(d["game_date"], errors="coerce")
    cutoff = pd.Timestamp(as_of).tz_localize(None) if pd.Timestamp(as_of).tzinfo else pd.Timestamp(as_of)
    d = d[d["game_date"].notna() & (d["game_date"] < cutoff)].copy()
    week = pd.to_numeric(d.get("week", pd.Series(index=d.index, dtype=float)), errors="coerce")
    d = d[week.between(1, 18) & d["field_goal_result"].notna()].copy()
    d["kick_distance"] = pd.to_numeric(d["kick_distance"], errors="coerce")
    d = d[d["kick_distance"].between(low, high)]
    if d.empty:
        raise ValueError("no field-goal history exists in this distance range")
    d["is_made"] = d["field_goal_result"].eq("made")
    d["is_blocked"] = d["field_goal_result"].eq("blocked")
    league_attempts = len(d)
    league_unblocked = d[~d["is_blocked"]]
    league_acc = float(league_unblocked["is_made"].mean()) if len(league_unblocked) else 0.8
    league_block = float(d["is_blocked"].mean())
    own = d[d["posteam"] == team]
    own_unblocked = own[~own["is_blocked"]]
    # Team accuracy and opponent blocks are shrunk to distance-specific league rates.
    accuracy_strength, block_strength = 30.0, 100.0
    own_made = int(own_unblocked["is_made"].sum())
    own_miss = int(len(own_unblocked) - own_made)
    defside = d[d["defteam"] == opponent]
    blocks = int(defside["is_blocked"].sum())
    nonblocks = int(len(defside) - blocks)
    rng = np.random.default_rng(2027 + distance + sum(ord(c) for c in team + opponent))
    accuracy_draws = rng.beta(
        max(own_made + accuracy_strength * league_acc, 0.1),
        max(own_miss + accuracy_strength * (1 - league_acc), 0.1), size=6000
    )
    block_draws = rng.beta(
        max(blocks + block_strength * league_block, 0.1),
        max(nonblocks + block_strength * (1 - league_block), 0.1), size=6000
    )
    makes = accuracy_draws * (1 - block_draws)
    low_prob, high_prob = np.percentile(makes, [10, 90])
    return {
        "team": team, "opponent": opponent, "yardline_100": y100,
        "estimated_kick_distance": distance, "distance_range": [low, high],
        "make_probability": float(makes.mean()), "interval_80": [float(low_prob), float(high_prob)],
        "team_attempts_in_range": int(len(own)), "opponent_defense_attempts_in_range": int(len(defside)),
        "league_attempts_in_range": league_attempts,
        "league_unblocked_make_rate": league_acc, "league_block_rate": league_block,
        "note": "Historical team accuracy shrunk to the league rate for this distance, adjusted for the opponent's shrunk historical block rate. Current kicker identity, snap/hold quality, and weather adjustments are not modeled.",
    }
