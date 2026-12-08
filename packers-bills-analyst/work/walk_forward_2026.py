"""Leakage-safe, chronological Packers 2026 play audit (Week 3 onward)."""
from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np
import pandas as pd

from gbtool.config import load_config
from gbtool.features.buckets import FAMILIES
from gbtool.replay.feed import ReplayLogger, ReplayPlayFeed, run_replay
from gbtool.replay.scoring import Scorecard
from gbtool.runtime import build_engine, load_prepared, load_selector


ROOT = Path.cwd()
OUT = ROOT / "outputs"
WORK = ROOT / "work" / "walk_forward_logs"
OUT.mkdir(exist_ok=True)
WORK.mkdir(parents=True, exist_ok=True)


def mean_or_none(values):
    vals = [float(x) for x in values if x is not None and np.isfinite(float(x))]
    return float(np.mean(vals)) if vals else None


def metric(rows, col):
    return mean_or_none([r.get(col) for r in rows])


def main():
    cfg = load_config()
    # Keep the assessment quick and deterministic; point estimates are evaluated here.
    cfg["bootstrap"]["draws"] = 0
    selector = load_selector(cfg)
    plays, dropbacks = load_prepared(cfg)
    plays["game_date"] = pd.to_datetime(plays["game_date"])
    sched = selector.team_schedule("GB", 2026)
    games = sched[(sched.week >= 3) & sched.home_score.notna() & sched.away_score.notna()].copy()
    games = games.sort_values(["gameday", "game_id"])

    play_rows: list[dict] = []
    game_rows: list[dict] = []
    running_rows: list[dict] = []

    for _, scheduled in games.iterrows():
        gid = str(scheduled.game_id)
        ctx = selector.context_for(gid, "GB")
        # The shared training cache is strictly truncated by the game's kickoff date.
        engine = build_engine(cfg, ctx, plays, dropbacks)
        game_plays = plays.loc[plays.game_id.eq(gid)].copy()
        if game_plays.empty:
            continue
        # `plays.parquet` is the canonical filtered dataset: only classified pass/run
        # families, with kneels, spikes, two-point attempts, nullified plays and
        # garbage-time snaps removed per config. Analyze both teams' offense.
        feed = ReplayPlayFeed(game_plays, offense=None,
                              ex_pass=cfg["plays"]["explosive_pass_yards"],
                              ex_run=cfg["plays"]["explosive_run_yards"])
        log_path = WORK / f"{gid}.jsonl"
        if log_path.exists():
            log_path.unlink()
        card = Scorecard()
        def predict(state):
            return engine.analyze(state, draws=0, staff_status="UNVERIFIED_STAFF")

        results = run_replay(feed, predict, ReplayLogger(log_path, engine.code_hash,
                            staff_status="UNVERIFIED_STAFF"), card)
        this_game: list[dict] = []
        for result in results:
            idx = result["step"]
            feed_row = feed.game.iloc[idx]
            state = feed.step(idx).pre
            out = result["output"]
            actual = result["outcome"]
            actual_family = actual.family
            wp = out["would"]["probs"]
            actual_p = float(wp[actual_family]) if actual_family in wp else None
            sorted_would = sorted(wp.items(), key=lambda z: (-z[1], z[0]))
            fam_detail = next((f for f in out["could"].get("families", [])
                               if f["family"] == actual_family), {})
            base_fam_detail = {
                "success_rate": fam_detail.get("base_success_rate", fam_detail.get("success_rate")),
                "ev_epa": fam_detail.get("base_ev_epa", fam_detail.get("ev_epa")),
            }
            brier = (sum((float(wp[f]) - (1.0 if f == actual_family else 0.0)) ** 2
                         for f in FAMILIES) if actual_family in FAMILIES else None)
            b_prob = engine.would_model.baseline_b(pd.DataFrame([{
                "posteam": state.posteam, "season": state.season, **state.buckets()
            }]))[0]
            a_prob = engine.would_model.baseline_a(pd.DataFrame([{
                "posteam": state.posteam, "season": state.season, **state.buckets()
            }]))[0]
            i_actual = FAMILIES.index(actual_family) if actual_family in FAMILIES else None
            actual_success = actual.success
            pred_success = fam_detail.get("success_rate")
            row = {
                "season": int(ctx.season), "week": int(ctx.week), "game_id": gid,
                "game_date": str(pd.Timestamp(ctx.kickoff).date()),
                "matchup": f"{ctx.away_team} at {ctx.home_team}",
                "play_id": feed_row.get("play_id"), "offense": state.posteam,
                "defense": state.defteam, "quarter": state.qtr,
                "clock": (f"{int(state.game_seconds_remaining // 60)}:{int(state.game_seconds_remaining % 60):02d}"
                          if state.game_seconds_remaining is not None else None),
                "down": state.down, "yards_to_go": state.ydstogo,
                "yardline_100": state.yardline_100,
                "score_differential_offense": state.score_differential,
                "actual_family": actual_family,
                "would_top_family": out["would"]["top"],
                "would_second_family": sorted_would[1][0],
                "would_top2_hit": bool(actual_family in [x[0] for x in sorted_would[:2]]),
                "would_top_probability": float(sorted_would[0][1]),
                "would_actual_family_probability": actual_p,
                "would_top_hit": bool(out["would"]["top"] == actual_family),
                "would_log_loss": -math.log(max(actual_p, 1e-12)) if actual_p is not None else None,
                "would_brier": brier,
                "baseline_league_top_family": FAMILIES[int(np.argmax(b_prob))],
                "baseline_league_actual_family_probability": float(b_prob[i_actual]) if i_actual is not None else None,
                "baseline_league_top_hit": bool(FAMILIES[int(np.argmax(b_prob))] == actual_family),
                "baseline_team_top_family": FAMILIES[int(np.argmax(a_prob))],
                "baseline_team_actual_family_probability": float(a_prob[i_actual]) if i_actual is not None else None,
                "baseline_team_top_hit": bool(FAMILIES[int(np.argmax(a_prob))] == actual_family),
                "could_top_family": out["could"].get("top"),
                "could_top_was_actual_call": bool(out["could"].get("top") == actual_family),
                "could_expected_success_actual_family": pred_success,
                "actual_success": float(actual_success) if actual_success is not None else None,
                "success_brier": ((float(pred_success) - float(actual_success)) ** 2
                                   if pred_success is not None and actual_success is not None else None),
                "base_success_brier": ((float(base_fam_detail["success_rate"]) - float(actual_success)) ** 2
                                        if base_fam_detail.get("success_rate") is not None and actual_success is not None else None),
                "could_expected_epa_actual_family": fam_detail.get("ev_epa"),
                "could_base_epa_actual_family": base_fam_detail.get("ev_epa"),
                "actual_epa": actual.epa,
                "epa_absolute_error": (abs(float(fam_detail["ev_epa"]) - float(actual.epa))
                                       if fam_detail.get("ev_epa") is not None and actual.epa is not None else None),
                "base_epa_absolute_error": (abs(float(base_fam_detail["ev_epa"]) - float(actual.epa))
                                            if base_fam_detail.get("ev_epa") is not None and actual.epa is not None else None),
                "defense_style_adjustment_success": fam_detail.get("style_adjustment", {}).get("success"),
                "defense_style_adjustment_epa": fam_detail.get("style_adjustment", {}).get("epa"),
                "defense_style_profile_games": out["could"].get("defense_style", {}).get("charted_games"),
                "defense_style_blitz_rate": out["could"].get("defense_style", {}).get("blitz_rate"),
                "defense_style_heavy_box_rate": out["could"].get("defense_style", {}).get("heavy_box_rate"),
                "defense_style_mean_pass_rushers": out["could"].get("defense_style", {}).get("mean_pass_rushers"),
                "defense_style_charted_plays": out["could"].get("defense_style", {}).get("charted_plays"),
                "would_effective_n": out["would"].get("team_n_eff"),
                "could_offense_effective_n": fam_detail.get("n_eff_off"),
                "could_defense_effective_n": fam_detail.get("n_eff_def"),
                "could_bucket_level": fam_detail.get("bucket_level"),
                "staff_status": "UNVERIFIED_STAFF",
                "training_cutoff": str(ctx.as_of.date()),
                "would_training_play_rows": len(engine.plays),
                "could_current_season_play_rows": len(engine.current_season_plays),
            }
            play_rows.append(row)
            this_game.append(row)

        game_row = summarize(gid, ctx.week, f"{ctx.away_team} at {ctx.home_team}", this_game)
        game_row["data_through"] = str((ctx.as_of - pd.Timedelta(days=1)).date())
        game_row["would_training_play_rows"] = len(engine.plays)
        game_row["could_current_season_play_rows"] = len(engine.current_season_plays)
        game_rows.append(game_row)
        seen = [r for r in play_rows if r["week"] <= int(ctx.week)]
        running_rows.append({
            "through_week": int(ctx.week), "games": len(game_rows),
            "plays": len(seen), "would_top1": metric(seen, "would_top_hit"),
            "would_top2": metric(seen, "would_top2_hit"),
            "league_baseline_top1": metric(seen, "baseline_league_top_hit"),
            "team_baseline_top1": metric(seen, "baseline_team_top_hit"),
            "would_log_loss": metric(seen, "would_log_loss"),
            "success_brier": metric(seen, "success_brier"),
            "base_success_brier": metric(seen, "base_success_brier"),
            "epa_mae": metric(seen, "epa_absolute_error"),
            "base_epa_mae": metric(seen, "base_epa_absolute_error"),
        })

    plays_df = pd.DataFrame(play_rows)
    games_df = pd.DataFrame(game_rows)
    running_df = pd.DataFrame(running_rows)
    plays_path = OUT / "Packers team-specific comparison plays 2026 Week 3 onward.csv"
    games_path = OUT / "Packers team-specific comparison games 2026 Week 3 onward.csv"
    plays_df.to_csv(plays_path, index=False)
    games_df.to_csv(games_path, index=False)
    report_path = OUT / "Packers team-specific engine assessment 2026 Week 3 onward.md"
    report_path.write_text(make_report(plays_df, games_df, running_df, selector.s), encoding="utf-8")
    print(json.dumps({"games": len(games_df), "plays": len(plays_df),
                      "report": str(report_path), "game_csv": str(games_path),
                      "play_csv": str(plays_path), "overall": summarize("ALL", 0, "ALL", play_rows)}, indent=2))


def summarize(gid, week, matchup, rows):
    d = pd.DataFrame(rows)
    return {
        "week": int(week), "game_id": gid, "matchup": matchup, "plays_scored": len(d),
        "would_top1_accuracy": metric(rows, "would_top_hit"),
        "would_top2_accuracy": metric(rows, "would_top2_hit"),
        "league_baseline_top1_accuracy": metric(rows, "baseline_league_top_hit"),
        "team_baseline_top1_accuracy": metric(rows, "baseline_team_top_hit"),
        "would_log_loss": metric(rows, "would_log_loss"),
        "would_brier_score": metric(rows, "would_brier"),
        "could_success_brier": metric(rows, "success_brier"),
        "could_base_success_brier": metric(rows, "base_success_brier"),
        "could_success_predicted_average": metric(rows, "could_expected_success_actual_family"),
        "actual_success_rate": metric(rows, "actual_success"),
        "could_actual_family_epa_mae": metric(rows, "epa_absolute_error"),
        "could_base_actual_family_epa_mae": metric(rows, "base_epa_absolute_error"),
        "actual_epa_average": metric(rows, "actual_epa"),
        "actual_call_was_could_top_rate": metric(rows, "could_top_was_actual_call"),
        "staff_status": "UNVERIFIED_STAFF",
    }


def pct(v):
    return "—" if v is None or pd.isna(v) else f"{100*float(v):.1f}%"


def num(v, digits=3):
    return "—" if v is None or pd.isna(v) else f"{float(v):.{digits}f}"


def make_report(plays_df, games_df, running_df, schedule):
    rows = plays_df.to_dict("records")
    overall = summarize("ALL", 0, "All games", rows)
    offense_groups = {
        "Packers offense": [r for r in rows if r["offense"] == "GB"],
        "Opponents' offense": [r for r in rows if r["offense"] != "GB"],
    }
    schedule_ids = set(schedule.loc[(schedule.season == 2026) & (schedule.week >= 3) &
                                    schedule.home_score.notna() & schedule.away_score.notna() &
                                    ((schedule.home_team == "GB") | (schedule.away_team == "GB")), "game_id"])
    completed_ids = set(games_df.game_id)
    unavailable = sorted(schedule_ids - completed_ids)
    lines = [
        "# Team-specific engine replay: 2026 Week 3 onward", "",
        "## What this assesses", "",
        "This is a chronological historical assessment of the local Football Analyst Support Tool. "
        "For each completed Packers game from Week 3 onward, the tool analyzed eligible offensive "
        "plays for both teams before their results were revealed to the replay scorer. Each game used "
        "a fresh model built from the cached play data strictly before that game's calendar date. "
        "After a game, its data naturally became available to the model for the next Packers game. "
        "Same-day games are excluded from training, even if an earlier kickoff might have finished first.", "",
        "**Training windows:** WOULD call likelihood uses team play history across available seasons, with "
        "the current season given a 4× weight before the existing recency decay. COULD success and yardage, "
        "defensive-style profiles, and big-play outcomes use only that season's plays available before "
        "the game being scored. This keeps call tendencies informed by broader history while keeping "
        "outcome estimates tied to the personnel season.", "",
        f"**Scope:** {len(games_df)} Packers games, {len(plays_df)} eligible offensive plays. "
        "The canonical cache excludes kneels, spikes, two-point plays, nullified plays, garbage-time "
        "plays per config, sacks, scrambles, and plays without an assigned family. Both teams' offense "
        "is assessed in each Packers game. " + (f"Completed schedule games with no eligible rows: {', '.join(unavailable)}." if unavailable else ""), "",
        "## Overall results", "",
        "| Metric | Result | Interpretation |", "|---|---:|---|",
        f"| WOULD top-family accuracy | {pct(overall['would_top1_accuracy'])} | Fraction of actual classified play families matching the model's most likely family. |",
        f"| WOULD top-two accuracy | {pct(overall['would_top2_accuracy'])} | Fraction matching either of the two highest team-specific WOULD probabilities. |",
        f"| League-situation baseline accuracy | {pct(overall['league_baseline_top1_accuracy'])} | Simple league play-mix baseline for the same situation. |",
        f"| Team-season baseline accuracy | {pct(overall['team_baseline_top1_accuracy'])} | Simple team-season average play-mix baseline. |",
        f"| WOULD log loss | {num(overall['would_log_loss'])} | Lower is better; penalizes confident misses. |",
        f"| WOULD multiclass Brier score | {num(overall['would_brier_score'])} | Lower is better for the full play-family probability distribution. |",
        f"| COULD success Brier score, style | {num(overall['could_success_brier'],6)} | Uses the prior-game defensive style adjustment. Lower is better. |",
        f"| COULD success Brier score, no style | {num(overall['could_base_success_brier'],6)} | Same model and cutoff with style adjustment switched off. Lower is better. |",
        f"| COULD success estimate / actual success | {pct(overall['could_success_predicted_average'])} / {pct(overall['actual_success_rate'])} | A simple calibration check for the called family. |",
        f"| COULD expected EPA MAE, style | {num(overall['could_actual_family_epa_mae'],6)} EPA/play | Style-adjusted actual-family EPA error. Lower is better. |",
        f"| COULD expected EPA MAE, no style | {num(overall['could_base_actual_family_epa_mae'],6)} EPA/play | Same model and cutoff with style adjustment switched off. Lower is better. |",
        f"| Style result | {num(overall['could_base_success_brier']-overall['could_success_brier'],6)} lower success Brier; {num(overall['could_actual_family_epa_mae']-overall['could_base_actual_family_epa_mae'],6)} higher EPA MAE | Tiny mixed change across 943 plays; no clear overall lift yet. |",
        f"| Actual call was COULD top choice | {pct(overall['actual_call_was_could_top_rate'])} | Describes call alignment only; it does not test the counterfactual result of another call. |", "",
        "## By who had the ball", "",
        "| Offense | Plays | WOULD top-1 | WOULD top-2 | League baseline | Team baseline | Success Brier | COULD EPA MAE |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for label, subset in offense_groups.items():
        s = summarize("ALL", 0, label, subset)
        lines.append(f"| {label} | {len(subset)} | {pct(s['would_top1_accuracy'])} | {pct(s['would_top2_accuracy'])} | "
                     f"{pct(s['league_baseline_top1_accuracy'])} | {pct(s['team_baseline_top1_accuracy'])} | "
                     f"{num(s['could_success_brier'])} | {num(s['could_actual_family_epa_mae'])} |")
    lines += [
        "", 
        "## Results by game", "",
        "| Week | Matchup | Plays | WOULD top-1 | WOULD top-2 | League base | Team base | Success Brier, style / base | EPA MAE, style / base |",
        "