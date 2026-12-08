# Implementation status

## Verified

- `nflreadpy` works for the live access path. The 2025 probe returned all requested play-by-play and schedule fields; betting-derived fields were identified for removal.
- Cached pulls completed for play-by-play, schedules, injuries, rosters, depth charts, snap counts, FTN, and available participation seasons. The local feature build produced 101,144 plays and 73,605 dropbacks.
- Unit tests pass (64); Ruff passes. Synthetic model and real-data API smoke checks pass with the explicit unverified-staff override.
- Raw pulls are timestamped parquet files with hashes in a local manifest and are excluded from Git.
- The decision view names the team with possession and its opposing defense. Each play family shows the selected offense's call rate, matchup success estimate and interval, value, turnovers, and separate offense/defense effective samples.
- The full-game view estimates possessions, passing yards, rushing yards, turnovers, sacks, penalties, and kickoff/punt return yards for both teams. It uses pregame regular-season data only, blends each team's per-game history with the opponent's corresponding defensive history, and shows historical 10th–90th ranges.
- The field-goal panel derives a kick distance from the clicked ball position (with an editable distance) and estimates make chance from distance-specific team history plus the opponent's shrunk block rate.

## Still needed for the full specification

- `coaches/staff.csv` now includes the coaching history supplied by the user for 2024–2026 and listed midseason changes. Rows remain unverified, there are role and team coverage gaps, and no game-specific confirmation stamps exist. A human must review and complete the registry; the normal app gate blocks until it is verified. The launcher offers an explicit override with a visible warning. See `coaches/README.md` for the exact gaps.
- Current-season participation data is not yet released by nflverse and is reported as unavailable until after the postseason.
- Injury effects and manual injury toggles, the optional NWS forecast, sequencing, the pregame recipe, fourth-down/WP analysis, and the v2 simulator are not implemented.
- The replay control API exists, but the fixed 1920x1080 recording layout and manual CSV replay import are unfinished.
- The WOULD implementation is hierarchical shrinkage, not the proposed multinomial model. The walk-forward runner compares it with two baselines, but the full held-out calibration plots, EOR validation, and scorecard artifacts are not complete.
- The local UI has an editable scoreboard, situation dropdowns, clickable field position, readable play-level results, full-game matchup ranges, and a distance-based field-goal estimator. Field-goal estimates do not identify a current kicker or adjust for weather. The full spec's additional pages, saved states, and Next Play controls are still unfinished.

The GitHub Pages option is unsuitable for the functional app: it cannot run the local Python service or use the local data cache. The runnable version is the local launcher. The connected `Product-Portfolio` repository currently contains only its root README; this app has not been pushed there.
