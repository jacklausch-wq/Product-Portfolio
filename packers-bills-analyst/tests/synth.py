"""Synthetic play-by-play with nflverse-like columns, for offline tests. Teams have planted effects so
shrinkage/matchup tests have real signal. Not real data."""

from __future__ import annotations

import numpy as np
import pandas as pd

TEAMS = ["GB", "BUF", "CHI", "DET", "MIN", "KC", "MIA", "NE"]
OFF_PASS_BIAS = {"GB": 0.10, "KC": 0.12, "CHI": -0.05}  # pass-rate tilt
OFF_EPA = {"GB": 0.05, "KC": 0.08, "CHI": -0.06}
DEF_EPA = {"BUF": -0.04, "MIA": 0.05}  # EPA allowed shift (negative = good defense)


def make_pbp(seed: int = 0, seasons=(2024, 2025), weeks: int = 8, plays_per_game: int = 70) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    rows = []
    for season in seasons:
        for week in range(1, weeks + 1):
            order = list(rng.permutation(TEAMS))
            for gi in range(0, len(order), 2):
                home, away = order[gi], order[gi + 1]
                date = pd.Timestamp(f"{season}-09-07") + pd.Timedelta(days=7 * (week - 1))
                gid = f"{season}_{week:02d}_{away}_{home}"
                n = plays_per_game
                pos = np.where(rng.random(n) < 0.5, home, away)
                dfn = np.where(pos == home, away, home)
                down = rng.integers(1, 5, n)
                ydst = np.clip(rng.integers(1, 15, n), 1, None)
                yl = rng.integers(2, 99, n)
                qtr = rng.integers(1, 5, n)
                gsr = (4 - qtr) * 900 + rng.integers(0, 900, n)
                hsr = np.where(qtr <= 2, gsr - 1800, gsr)
                hsr = np.clip(hsr, 0, 1800)
                sd = rng.integers(-14, 15, n)
                pbias = np.array([OFF_PASS_BIAS.get(t, 0.0) for t in pos])
                is_pass = rng.random(n) < (0.55 + pbias + 0.03 * (ydst > 7))
                sack = is_pass & (rng.random(n) < 0.07)
                scr = is_pass & ~sack & (rng.random(n) < 0.03)
                air = np.where(is_pass & ~sack & ~scr, np.round(rng.gamma(2.0, 4.0, n) - 1), np.nan)
                run_loc = np.where(~is_pass, rng.choice(["left", "middle", "right"], n), None)
                run_gap = np.where(~is_pass, rng.choice(["guard", "tackle", "end", None], n), None)
                base = np.where(is_pass, -0.02, -0.08)
                off = np.array([OFF_EPA.get(t, 0.0) for t in pos])
                de = np.array([DEF_EPA.get(t, 0.0) for t in dfn])
                epa = base + off + de + rng.normal(0, 1.2, n)
                epa = np.where(sack, -1.5 + rng.normal(0, 0.3, n), epa)
                yds = np.where(
                    is_pass,
                    np.where(rng.random(n) < 0.6, np.round(np.nan_to_num(air, nan=0) * 0.8 + rng.normal(2, 3, n)), 0),
                    np.round(rng.gamma(1.6, 2.6, n)),
                ).astype(float)
                yds = np.where(sack, -rng.integers(3, 9, n), yds)
                ptype = np.where(is_pass, "pass", "run")
                df = pd.DataFrame(
                    {
                        "game_id": gid,
                        "game_date": date,
                        "season": season,
                        "week": week,
                        "posteam": pos,
                        "defteam": dfn,
                        "home_team": home,
                        "away_team": away,
                        "play_type": ptype,
                        "qb_scramble": scr.astype(float),
                        "sack": sack.astype(float),
                        "qb_dropback": is_pass.astype(float),
                        "air_yards": air,
                        "run_location": run_loc,
                        "run_gap": run_gap,
                        "yards_gained": yds,
                        "epa": epa,
                        "wpa": epa * 0.02,
                        "success": (epa > 0).astype(float),
                        "wp": rng.uniform(0.2, 0.8, n),
                        "down": down.astype(float),
                        "ydstogo": ydst.astype(float),
                        "yardline_100": yl.astype(float),
                        "qtr": qtr.astype(float),
                        "game_seconds_remaining": gsr.astype(float),
                        "half_seconds_remaining": hsr.astype(float),
                        "score_differential": sd.astype(float),
                        "interception": (is_pass & ~sack & (rng.random(n) < 0.02)).astype(float),
                        "fumble_lost": (rng.random(n) < 0.005).astype(float),
                        "penalty": 0.0,
                        "qb_kneel": 0.0,
                        "qb_spike": 0.0,
                        "two_point_attempt": 0.0,
                        "posteam_timeouts_remaining": 3.0,
                        "defteam_timeouts_remaining": 3.0,
                        "roof": "outdoors",
                        "surface": "grass",
                        "temp": 60.0,
                        "wind": 5.0,
                        "weather": "clear",
                        "location": "Home",
                    }
                )
                rows.append(df)
    out = pd.concat(rows, ignore_index=True)
    out["play_id"] = np.arange(len(out))
    return out


def make_schedule(pbp: pd.DataFrame) -> pd.DataFrame:
    g = (
        pbp.groupby("game_id")
        .agg(
            season=("season", "first"),
            week=("week", "first"),
            gameday=("game_date", "first"),
            home_team=("home_team", "first"),
            away_team=("away_team", "first"),
        )
        .reset_index()
    )
    g["gametime"] = "13:00"
    g["home_score"], g["away_score"] = 24.0, 20.0
    g["roof"], g["surface"], g["temp"], g["wind"], g["location"] = "outdoors", "grass", 60.0, 5.0, "Home"
    g["home_coach"], g["away_coach"] = "Coach H", "Coach A"
    return g
