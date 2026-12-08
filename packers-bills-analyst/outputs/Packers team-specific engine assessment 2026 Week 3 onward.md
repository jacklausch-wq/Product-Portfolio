# Team-specific engine replay: 2026 Week 3 onward

## What this assesses

This is a chronological historical assessment of the local Football Analyst Support Tool. For each completed Packers game from Week 3 onward, the tool analyzed eligible offensive plays for both teams before their results were revealed to the replay scorer. Each game used a fresh model built from the cached play data strictly before that game's calendar date. After a game, its data naturally became available to the model for the next Packers game. Same-day games are excluded from training, even if an earlier kickoff might have finished first.

**Training windows:** WOULD call likelihood uses team play history across available seasons, with the current season given a 4× weight before the existing recency decay. COULD success and yardage, defensive-style profiles, and big-play outcomes use only that season's plays available before the game being scored. This keeps call tendencies informed by broader history while keeping outcome estimates tied to the personnel season.

**Scope:** 10 Packers games, 943 eligible offensive plays. The canonical cache excludes kneels, spikes, two-point plays, nullified plays, garbage-time plays per config, sacks, scrambles, and plays without an assigned family. Both teams' offense is assessed in each Packers game. 

## Overall results

| Metric | Result | Interpretation |
|---|---:|---|
| WOULD top-family accuracy | 42.8% | Fraction of actual classified play families matching the model's most likely family. |
| WOULD top-two accuracy | 70.7% | Fraction matching either of the two highest team-specific WOULD probabilities. |
| League-situation baseline accuracy | 44.3% | Simple league play-mix baseline for the same situation. |
| Team-season baseline accuracy | 39.9% | Simple team-season average play-mix baseline. |
| WOULD log loss | 1.367 | Lower is better; penalizes confident misses. |
| WOULD multiclass Brier score | 0.698 | Lower is better for the full play-family probability distribution. |
| COULD success Brier score, style | 0.250179 | Uses the prior-game defensive style adjustment. Lower is better. |
| COULD success Brier score, no style | 0.250017 | Same model and cutoff with style adjustment switched off. Lower is better. |
| COULD success estimate / actual success | 44.3% / 46.0% | A simple calibration check for the called family. |
| COULD expected EPA MAE, style | 0.783787 EPA/play | Style-adjusted actual-family EPA error. Lower is better. |
| COULD expected EPA MAE, no style | 0.783026 EPA/play | Same model and cutoff with style adjustment switched off. Lower is better. |
| Style result | -0.000161 lower success Brier; 0.000761 higher EPA MAE | Tiny mixed change across 943 plays; no clear overall lift yet. |
| Actual call was COULD top choice | 9.3% | Describes call alignment only; it does not test the counterfactual result of another call. |

## By who had the ball

| Offense | Plays | WOULD top-1 | WOULD top-2 | League baseline | Team baseline | Success Brier | COULD EPA MAE |
|---|---:|---:|---:|---:|---:|---:|---:|
| Packers offense | 454 | 41.6% | 71.8% | 43.2% | 42.5% | 0.246 | 0.811 |
| Opponents' offense | 489 | 44.0% | 69.7% | 45.4% | 37.4% | 0.254 | 0.759 |

## Results by game

| Week | Matchup | Plays | WOULD top-1 | WOULD top-2 | League base | Team base | Success Brier, style / base | EPA MAE, style / base |
|---:|---|---:|---:|---:|---:|---:|---:|---:|
| 3 | ATL at GB | 88 | 51.1% | 80.7% | 52.3% | 53.4% | 0.267 / 0.266 | 0.773 / 0.773 |
| 4 | GB at TB | 103 | 43.7% | 71.8% | 47.6% | 38.8% | 0.252 / 0.251 | 0.798 / 0.793 |
| 5 | CHI at GB | 72 | 51.4% | 83.3% | 51.4% | 47.2% | 0.254 / 0.254 | 0.788 / 0.785 |
| 6 | DAL at GB | 93 | 53.8% | 73.1% | 50.5% | 45.2% | 0.245 / 0.244 | 0.832 / 0.832 |
| 7 | GB at DET | 127 | 40.9% | 67.7% | 49.6% | 38.6% | 0.249 / 0.250 | 0.815 / 0.815 |
| 8 | CAR at GB | 100 | 50.0% | 77.0% | 46.0% | 47.0% | 0.235 / 0.234 | 0.685 / 0.685 |
| 9 | GB at NE | 74 | 37.8% | 60.8% | 37.8% | 35.1% | 0.238 / 0.239 | 0.872 / 0.874 |
| 10 | MIN at GB | 81 | 42.0% | 69.1% | 37.0% | 34.6% | 0.252 / 0.251 | 0.783 / 0.782 |
| 12 | GB at LA | 100 | 28.0% | 63.0% | 28.0% | 31.0% | 0.255 / 0.256 | 0.742 / 0.742 |
| 13 | GB at NO | 105 | 33.3% | 63.8% | 41.9% | 30.5% | 0.254 / 0.255 | 0.767 / 0.767 |

## Performance over time

| Through week | Games | Plays | WOULD top-1 | WOULD top-2 | League base | Team base | Success Brier, style / base | EPA MAE, style / base |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 3 | 1 | 88 | 51.1% | 80.7% | 52.3% | 53.4% | 0.267 / 0.266 | 0.773 / 0.773 |
| 4 | 2 | 191 | 47.1% | 75.9% | 49.7% | 45.5% | 0.259 / 0.258 | 0.787 / 0.784 |
| 5 | 3 | 263 | 48.3% | 77.9% | 50.2% | 46.0% | 0.258 / 0.257 | 0.787 / 0.784 |
| 6 | 4 | 356 | 49.7% | 76.7% | 50.3% | 45.8% | 0.254 / 0.254 | 0.799 / 0.797 |
| 7 | 5 | 483 | 47.4% | 74.3% | 50.1% | 43.9% | 0.253 / 0.253 | 0.803 / 0.802 |
| 8 | 6 | 583 | 47.9% | 74.8% | 49.4% | 44.4% | 0.250 / 0.249 | 0.783 / 0.782 |
| 9 | 7 | 657 | 46.7% | 73.2% | 48.1% | 43.4% | 0.249 / 0.248 | 0.793 / 0.792 |
| 10 | 8 | 738 | 46.2% | 72.8% | 46.9% | 42.4% | 0.249 / 0.249 | 0.792 / 0.791 |
| 12 | 9 | 838 | 44.0% | 71.6% | 44.6% | 41.1% | 0.250 / 0.249 | 0.786 / 0.785 |
| 13 | 10 | 943 | 42.8% | 70.7% | 44.3% | 39.9% | 0.250 / 0.250 | 0.784 / 0.783 |

## How to read the assessment

WOULD can be scored directly because the actual play family is observed. Compare its accuracy and log loss with both simple baselines: beating the baselines is stronger evidence that team and situation detail helped. COULD's success and EPA estimates can be checked for the family the offense actually chose. The tool cannot prove that its suggested alternative would have done better, because the game contains no outcome for a play that was not run. Top-two accuracy means that the actual call matched one of the two highest team-specific WOULD probabilities; it measures coverage, not probability calibration.

These are small, sequential samples from one team's schedule; per-game rates can swing sharply. Style versus no-style uses the same game cutoff and estimator for a paired comparison. This is descriptive evidence, not proof that the tool is predictive or validated. The run uses point estimates (bootstrap draws set to zero), so COULD values omit uncertainty intervals.

Defensive charting uses prior-game FTN counts only: blitz rate (one or more charted blitzers), heavy-box rate (7+ defenders in the box on runs), and average pass rushers. Coverage labels such as man/zone are not in the cached charting fields and are not modeled. A regularized regression estimates a style correction relative to the neutral historical style profile; this is an empirical adjustment, not a causal effect.

**Staff caveat:** this historical replay does not model coaching staff as a numeric feature. The live 2026 Week 14 Packers–Bills matchup has a separate official-source staff verification record; the replay does not retroactively certify the staffs in earlier games.

**Data cutoff:** cached data pulled 2026-12-08; completed games were included only through the latest cached play-by-play date. The play-level CSV records each game’s cutoff and training-row count.

### Files

- `Packers team-specific comparison games 2026 Week 3 onward.csv`: per-game metrics.
- `Packers team-specific comparison plays 2026 Week 3 onward.csv`: pre-play predictions, style profile, and actual outcomes for each scored play.
