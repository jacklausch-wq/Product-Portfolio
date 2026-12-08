Packers vs Bills Analyst Tool: Build Spec for a Coding Agent
Version 1 spec. Local, free, non-commercial portfolio project.
1. Mission
Build a local decision-support tool for a Green Bay Packers analyst preparing for, and watching, a game against the Buffalo Bills. For any game situation it answers two questions side by side:
• WOULD: what the Packers usually do here (a probability distribution over play families).
• COULD: what the Packers could do instead that historically produces the most value against this Bills defense, in this environment, with these injuries.
It also provides a pregame game recipe, sequencing guidance, 4th-down guidance, and an Explosive Opportunity Rating (EOR) meter. It recommends based on history. It never claims optimal or proven, and it does not predict game outcomes.
Principles:
1.  Deterministic scripts and statistics produce every number. No LLM in the numeric path.
2.  Every number ships with a sample size and an uncertainty interval.
3.  Context is always on: home/away, roof, surface, weather, and injuries for both teams are applied to every output and visible on every screen.
4.  Evaluation is built in from day one (replay harness, leakage guards, baselines).
5.  Simple methods first. Add complexity only when it beats the simpler method on held-out games.
2. Hard constraints
• Runs entirely on the user’s machine. No cloud services, no accounts.
• Data comes from nflverse only. nflverse is not a REST API: it is open datasets published as GitHub releases plus helper packages. Use nflreadpy (the Python port of nflreadr) if it installs cleanly, else nfl_data_py, else download the parquet files from the nflverse-data GitHub releases directly. Verify what works before building on it. Cache everything locally as parquet with a pull timestamp.
• No betting or prediction-market data and no betting lines. nflverse play-by-play includes columns derived from betting lines (spread_line, total_line, vegas_wp, vegas_home_wp and similar). Do not use them as features or outputs. Use the model-based wp column instead.
• Non-commercial: no ads, paywall, monetization, or NFL/team logos. Footer on every page: Independent project, not affiliated with or endorsed by the NFL or any team. Include a Credits page crediting nflverse (CC-BY 4.0) and any data provider named in the datasets used.
• FTN charting data (play action, screens, RPO and similar) is share-alike licensed according to nflverse’s licensing notes. The repository will be open-source, so FTN is ON by default (config flag ftn.enabled: true) and unlocks play-action and similar charting. Publish the repo with attribution and license choices compatible with share-alike terms (check nflverse’s licensing notes), and have the ingest script pull FTN files locally rather than committing them. The core must still run with the flag off.
3. Agent or not: decision
No agent in the core. Lookups, shrinkage statistics, and simulations are deterministic, reproducible, explainable, and scoreable. An LLM adds nondeterminism and cost and cannot be backtested cleanly.
Optional v2, behind a flag, off by default, local model only (for example via Ollama):
• Natural-language input: parse free-form messages that the shorthand parser in 16.1 cannot handle into the structured situation JSON, which the engine then answers.
• Narration: rephrase an engine result JSON into two plain sentences. It may not compute, change, or add numbers. Validate that every number in the narration appears in the input JSON.
4. Stack
Python 3.11+, pandas (or polars), DuckDB for fast lookups, numpy, scikit-learn, scipy and statsmodels for shrinkage and mixed effects, LightGBM optional, FastAPI for a local engine API with a lightweight web frontend (Streamlit is fine for a first prototype, but the Replay Director needs the control API in 16.2), pytest, ruff. Pin everything in pyproject.toml. One CLI: python -m gbtool with subcommands ingest, build, serve, replay, backtest.
5. Data layer
Pull and cache (seasons configurable; default last 3 completed seasons plus the current one for league baselines and league-wide context effects, which need volume; team profiles follow the coach-aware priors in 7.8):
• Play-by-play: down, ydstogo, yardline_100, game_seconds_remaining, half_seconds_remaining, qtr, score_differential, posteam, defteam, timeouts remaining for both teams, play_type, pass_length, air_yards, pass_location, run_location, run_gap, yards_gained, epa, wpa, wp, success, qb_dropback, qb_scramble, sack, interception, fumble_lost, penalty, shotgun, no_huddle, game_id, game_date, season, week, roof, surface, temp, wind, weather, location, home_team, away_team, xpass, pass_oe.
• Schedules: roof, surface, stadium, home/away, neutral site, temp, wind, kickoff time. For upcoming games temp and wind are usually blank, so weather comes from the UI.
• Injuries: weekly report status and practice status by player and position.
• Rosters, depth charts, snap counts: to value players and identify backups.
• Participation: who is on the field, personnel and formation where available (optional enrichment).
• FTN charting: optional flag.
Store raw pulls in data/raw with a manifest (source, pull time, row counts, hash). Never mutate raw files.
5.1 Game selector and as-of cutoff (any game)
The tool is team-agnostic and works for any game on any team’s schedule. Nothing is hard-coded to GB or BUF.
• GameContext: (game_id, focus_team, as_of). The focus team defaults to GB in config. The opponent, home/away, venue, roof, surface, and kickoff time come from the nflverse schedule. A selector lists the focus team’s full schedule (past, next, future) and also allows a hypothetical matchup of any two teams with a chosen venue.
• As-of cutoff: every input (play-by-play, injuries, rosters, depth charts, FTN) is filtered to data from strictly before the selected game’s kickoff, and the code asserts it. Injuries use the report for that game’s week.
• Mode follows the date: a past game opens in replay mode. The next game opens in pregame mode with the Live State Console available. A game weeks away runs in pregame mode on all data through the latest completed week, with a banner (data through week N, M games not yet played) and wider intervals.
• Season edges: Week 1 and early-season games have little current-season data, so priors (coach history, prior-season carryover) dominate, and the UI shows a Preseason priors flag. Bye weeks and playoff or neutral-site games come from schedule fields. v2 option: scale last season’s carryover by roster continuity (share of last season’s snaps still on the roster).
• Lookbacks: league baselines and league-wide context effects use the last 3 completed seasons plus the current one. Coach histories reach up to 5 seasons back (7.8).
• Registry coverage: for the selected game, the coach resolver (7.8) needs the staff of both teams and prints a missing-rows report and runs the staff verification gate (7.9) before the run.
6. Core definitions (all in config.yaml, all displayed in the UI)
Play filter for efficiency estimates: pass and run plays only; exclude kneels, spikes, two-point tries, and plays nullified by penalty. Optional garbage-time filter (wp below 0.05 or above 0.95), on by default.
Offensive play families:
• run_inside: run_location middle or run_gap guard.
• run_edge: run_gap end or tackle, otherwise left/right runs.
• pass_short: air_yards under 10, including behind the line.
• pass_medium: air_yards 10 to 19.
• pass_deep: air_yards 20 or more.
Sacks and scrambles have no target depth. Model them as a situation-level dropback overhead (sack rate and scramble value) added to every pass family’s expected value, not as a family.
Situation buckets (hierarchical, fine to coarse; fall back to a coarser bucket whenever effective sample size is below the threshold, and say so in the UI):
• Down.
• Distance: short 1-3, medium 4-6, long 7-10, very long 11+.
• Field zone by yardline_100 (yards from the opponent end zone): backed_up 90+, own_side 51-89, opp_side 21-50, red_zone 11-20, goal_line 10 or less.
• Score state: trail_big (-9 or worse), trail (-8 to -1), tied, lead (1 to 8), lead_big (9+).
• Clock state: normal, end_of_half (2:00 or less in Q2 or Q4), late_Q4 (5:00 or less).
• Optional timeouts bucket.
Example: 2nd and 4 on the Packers’ own 39 maps to down 2, medium, own_side (yardline_100 = 61), plus the current score and clock state.
Environment buckets: roof class (outdoors, dome or closed, open roof), surface (grass, turf), wind (under 10, 10-14, 15+ mph), temperature (32 or below, 33-49, 50-79, 80+), precipitation (none, rain, snow; parsed from the weather text), venue (home, away, neutral).
Explosive: pass gain of 20+ yards, run gain of 10+ yards (configurable; shown on screen).
7. Estimation engine
7.1 Team profiles. For each team, side (offense or defense), family, and bucket at every hierarchy level, store: n, effective n, mean EPA, success rate, explosive rate, sack, interception and fumble rates, mean yards. Use recency weights: exponential decay by game age, half-life 8 games by default, with the current season weighted up. Rebuild per as-of date for replay. Regime changes are handled by the coach registry and coach-aware priors in 7.8; the rules in this paragraph are the fallback when a coach has no usable history. For a unit with a regime change, give games before the change a heavily reduced weight (default multiplier 0.15, configurable) or drop them, shrink the unit more strongly toward the league (optionally toward a prior built from the new coordinator’s earlier unit, off by default), widen its intervals, and show a New scheme flag with the number of games since the change. nflverse carries head coach per game but not coordinators, so the coach registry in 7.8 is built and reviewed separately.
7.2 League baselines per bucket and family.
7.3 Shrinkage (partial pooling). For each team-bucket-family cell, deviation = team mean minus league mean. Shrunk deviation = n_eff / (n_eff + k) times raw deviation, with k = within-cell variance divided by between-team variance, estimated by method of moments per metric (clamped to sane limits). Shrink hierarchically: fine-bucket estimates shrink toward the same team’s coarser-bucket estimate, then toward the league. Shrink rates on the logit scale or with beta-binomial priors.
7.4 Matchup estimate for Packers offense vs Bills defense in bucket b, family f:
E[metric] = league(b, f) + a_off x dev_GB_off(b, f) + a_def x dev_BUF_def(b, f) + environment adjustment + injury adjustment
Start with a_off = a_def = 1. Tune the a values on held-out games in the backtest, never on a single game. V2 option: an opponent-adjusted ridge regression on league-wide play data (offense team, defense team, family-by-bucket effects, environment) and compare it with the additive model on held-out weeks. Keep whichever has lower out-of-sample error.
7.5 Uncertainty. Cluster bootstrap by game (resample games, not plays), 500 draws by default, precomputed and cached per as-of date and bucket so lookups take under 5 ms. Report 80% intervals and P(best) per family.
7.6 Objective. Default is EPA per play. Switch to a WPA-based objective (or a blend) in high-leverage states: late Q4, or when win probability is outside 0.2 to 0.8. When trailing late, add need-based ranking: probability of gaining the needed yards and probability of an explosive play.
7.7 Recommendation output per situation, per family: expected value, success rate, explosive rate, sack and turnover cost, 80% interval, n_eff, P(best), and the adjustments applied. Recommended mix: mix_f = P(best_f) from the bootstrap draws (optionally tempered by an exponent). When one family clearly dominates it gets nearly all the weight; when families are statistically close the mix is blended. Show a note that efficiency drops as frequency rises and defenses adjust.
7.8 Coach-aware priors (the people behind each unit)
Calls come from coaches; results come from players. So coach history is a strong prior for WOULD (tendencies) and a weaker prior for COULD (efficiency).
• Coach registry (coaches/staff.csv and coaches/careers.csv): per team-season and role (head coach, offensive coordinator, defensive coordinator, special teams coordinator, offensive play-caller, defensive play-caller): the person, effective weeks, and a play_caller flag. Assumption: the Packers head coach calls the offensive plays. Play-caller is explicit per team-season so it can be changed. Where a head coach calls plays, the head coach overrides the titled coordinator. Mid-season changes are recorded by week range.
• Where it comes from: nflverse gives only the head coach per game (home_coach and away_coach in schedules). Coordinators and play-callers must come from elsewhere. Build the registry once, at development time: the coding agent researches public sources (for example Wikipedia team-season articles and team staff announcements), writes rows with source_url and verified columns, and the user reviews them. Apart from the verification step in 7.9, runtime stays offline. A registry builder prints a missing-rows report for any selected game.
• Career chain: each coach has stints (team, role, seasons). For a selected game, resolve both staffs, then pull each play-caller’s and coordinator’s stints within the lookback (default 5 seasons) from play-by-play, attributing plays by team, season, week range, and side of the ball. This covers coaches who changed roles or teams: Jonathan Gannon (Packers defensive coordinator in 2026, with earlier stints as a head coach and as an Eagles defensive coordinator) and an opposing head coach who previously coordinated an offense elsewhere, such as the Bears’ head coach, formerly the Lions’ offensive coordinator.
• Two separate priors:
    1.  Tendency prior (WOULD): family mix by situation, pass rate over expected, 4th-down aggressiveness, tempo and no-huddle rate, play action and motion (FTN), and on defense blitz and rush counts, coverage and man/zone mix, and box counts where participation data exists. Default weights: same coach and same team 1.0; same coach, other team 0.6; same coach, different role (head coach vs coordinator) 0.4; decay by age with a 2-season half-life.
    2.  Efficiency prior (COULD): EPA, success, and explosive rates by family and bucket. These depend on players, so other-team coach history gets a much lower weight (default 0.2) and the current team’s own games dominate as they accumulate.
• Bayesian updating: posterior = coach prior (as pseudo-observations, effective n capped, default 150 plays) plus current team-season games. Early season leans on coach history; by mid-season current games dominate. Every unit shows its Prior vs Current mix (for example 62% prior, 38% current) and the number of games in the current regime.
• Special teams: a new coordinator mainly changes fake-punt, onside-kick, and return-scheme tendencies. Track the coordinator in the registry and use it only in the kickoff, punt, and 4th-down modules, flagged as low impact. Kicker and punter performance comes from player data, not the coordinator.
• Fallbacks: a first-time play-caller with no NFL history uses the unit’s current-season data with strong shrinkage toward the league, plus the previous coordinator’s tendencies at low weight, and shows a New play-caller, no history flag.
• Validation: backtest coach-aware priors against team-only priors on held-out games, especially weeks 1-6 and games after coaching changes. Keep the coach prior only where it lowers out-of-sample log loss (WOULD) or error (COULD), and report both in the scorecard.
• Caveat: scheme transfers poorly when personnel differs a lot, so all weights are config values tuned by backtest.
7.9 Staff verification gate (every game, always on)
Before any analysis, replay, or live session for a game, the tool verifies who holds each coaching role for both teams as of that game. No game runs on unverified staff unless the user explicitly overrides, and an override is shown on screen and written to the log.
• Roles checked per team: head coach, offensive coordinator, defensive coordinator, special teams coordinator, offensive play-caller, defensive play-caller. Record who held each role for that game’s week, including interim coaches and mid-season play-calling handoffs.
• Automatic checks: head coach against the nflverse schedule fields (home_coach and away_coach) for completed games, and against the latest registry for upcoming ones; registry rows cover the game’s season and week with no gaps or overlaps; each play-caller is a person on that team’s staff for that week.
• Source check: python -m gbtool coaches verify --game <id> fetches at least one configured public source per team (for example the Wikipedia team-season staff section) and compares names with the registry. Fetching is a network step, like the ingest. Any mismatch, missing role, or unparseable page yields NEEDS_REVIEW with a side-by-side diff. The coding agent may research and propose the fix, but only the user confirms.
• Confirmation stamp: the user confirms in the UI, one click per team. Stamp fields: verified_by, verified_at, source_url, source_date, game_id, and the role list. For upcoming games a stamp is valid only if it is dated in the game’s week or later and within 7 days of the analysis (config), because coaches get fired and play-calling duties move. For past games a confirmed stamp is tied to the game_id and stays valid.
• Gate behavior: VERIFIED lets everything run. NEEDS_REVIEW or STALE blocks analysis by default and shows what to confirm. An override flag (--allow-unverified) runs with a red UNVERIFIED STAFF banner on every panel, and every log line and scorecard row carries staff_status.
• UI: the Context Bar shows both staffs (head coach, coordinators, play-callers) with a status badge and source date. Clicking it opens the diff and the source links.
• Backtests: only games with VERIFIED staff enter the scorecard. The report lists how many games were excluded and why.
• Why it matters: the coach-aware priors in 7.8 take their histories from these rows, so a wrong coordinator would silently corrupt the tendency prior.
8. Context adjustments (always on)
A persistent Context Bar and an Adjustments Applied panel (raw value, adjustment, adjusted value, uncertainty) appear on every output, with a raw vs adjusted toggle.
8.1 Home, away, neutral. Estimate league-wide home effects by family and apply them as small shrunk adjustments. Use the Packers’ and Bills’ own home/away splits only as shrunk deviations, never raw.
8.2 Roof, surface, weather. Estimate effects league-wide, not by slicing team data thin. Fit on league play data: family EPA, success, explosive rate, and pass/run rate against team effects, situation bucket, roof class, surface, wind bucket, temperature bucket, precipitation, and home, using ridge or mixed effects with game as the cluster for standard errors. Apply the partial effects to the matchup estimate and as features in the likely-call model. Also compute team-specific modifiers (for example Bills defense in wind or cold; Packers offense indoors vs outdoors) as shrunk deviations.
8.3 Weather input. For the target game, use a manual input panel (roof, surface, temp, wind mph, precipitation), prefilled from schedule data when present. Optional flag weather.fetch: nws pulls a forecast from the free National Weather Service API (api.weather.gov, no key). On by default for upcoming games: fetch once when the target game is selected, and let the user override any value. With the flag off, the app works fully offline after ingest. Replay mode uses recorded observed weather and labels results as slightly optimistic, since a real pregame has only a forecast.
8.4 Injuries. Ingest the injury report, rosters, and depth charts for both teams for the target week.
• Availability by status: learn the probability a player plays given report status and practice status empirically from history. No hard-coded guesses.
• Player importance by usage: QB (dropbacks, EPA), RB (carry share), WR and TE (target and air-yards share), OL (starts and snaps, number of starters out, continuity), DL and edge (pressure and sack share), LB, CB and S (coverage snaps).
• Effects: league-wide ridge regression of team-game family EPA, sack rate, and explosive rate on availability-weighted position-group losses, with strong shrinkage. A QB change swaps in the backup’s own shrunk profile, pulled toward replacement level. OL losses affect sack rate and pass efficiency. Secondary and pass-rush losses on the Bills side shift Bills pass-defense weakness by depth.
• UI: an injury panel per team listing each key absence with its estimated effect per family and interval, plus manual in/out overrides that recompute everything. In-game injuries are manual toggles, because public data has no real-time feed.
• Never infer unreported injuries.
8.5 Add divisional and neutral-site flags as context features only if they improve out-of-sample error.
9. WOULD: likely-call model
Target: the family of the offense’s actual play (five families, plus run/pass rollup). Fit a league-wide multinomial model with team-specific tendency offsets (penalized team-by-feature terms), using LightGBM or multinomial logistic regression, recency-weighted.
Decision-time features only: down, distance, yardline_100, score differential, time, timeouts, wp, quarter, home/away, roof, surface, wind, temperature, precipitation. Formation, personnel, and shotgun are known only after the offense lines up, so they are not v1 features. Optional later mode: post-personnel.
Output: probability per family with an interval. Evaluate with log loss and Brier score against (A) the team’s own season-average family distribution and (B) the league situation average. Compare the run/pass split with nflfastR’s xpass. Include a calibration plot.
10. Verdict logic (WOULD vs COULD)
EV_would = sum over families of p_would(f) x EV(f), using the same matchup estimates. Gap = EV of the best mix minus EV_would, with a bootstrap interval.
Labels:
• Aligned: the top likely family equals the top recommended family, or the gap interval includes zero.
• Value gap: gap is at least 0.05 EPA (configurable) and P(gap > 0) is at least 0.8. Show the EPA left on the table per snap.
• Deliberate tradeoff: the likely call has lower EPA but higher WPA, or fits the game state (clock burn, protecting a lead). Show both objectives.
• Low confidence: n_eff is below the threshold. Show which coarser bucket was used.
Always display: Public data cannot see personnel, game plan, or film.
11. Explosive Opportunity Rating (EOR)
For each family in the current situation:
• p_exp = matchup-adjusted explosive probability (logit-scale shrinkage, same context adjustments).
• upside = shrunk mean EPA of explosive plays in the bucket.
• cost = shrunk expected EPA lost to failure modes (sack, interception, fumble, negative-yardage play).
• raw_score = p_exp x upside minus cost_weight x cost.
• EOR = percentile (0-100) of raw_score within the precomputed league-wide distribution of situation-by-family cells. Bands: Low under 40, Moderate 40-70, High 70-90, Elite above 90.
UI: a horizontal meter per family showing the band, p_exp with interval, and n_eff; gray it out when n_eff is below the threshold. Add one headline Explosive Window: the family with the highest EOR and its band. Show the explosive definition on screen.
Validation on held-out games: calibration of predicted p_exp against realized rate, lift (realized explosive rate and EPA in High and Elite situations vs Low), and Brier score vs a league-average baseline.
12. Pregame game recipe
v1 (aggregated):
• Pace and possessions: from both teams’ seconds per play, no-huddle rate, and drive-duration distributions, adjusted for weather and expected game script. Output possessions per team as a range, not a point.
• Situation frequencies: the expected distribution of the Packers’ snaps over situation buckets (blend of Packers offense, Bills defense, league).
• Recipe: the sum over buckets of frequency x recommended mix gives expected pass attempts by depth (short, medium, deep) and carries (inside, edge), with ranges from the bootstrap. Show the Packers’ normal usage (WOULD) beside it so the analyst sees where the recipe differs.
• 4th down: see section 14.
v2 (simulator): Monte Carlo of full games (5,000+ sims) sampling outcomes from matchup-adjusted empirical yardage and turnover distributions, with a policy defined by a few parameters (early-down pass rate in neutral script, depth mix, 4th-down aggression, tempo). Search the parameters (random or Bayesian) to maximize win probability and report sensitivity: a flat optimum means many recipes are about equally good. Report 10th-90th percentile ranges for every output.
13. Situational analysis and sequencing
Situation page inputs: quarter, clock, down, distance, yard line, score, timeouts, plus the persistent context. Panels: Would, Could, Verdict, EOR meters, 4th-down panel when applicable, next-two-plays tree, Bills weakness list (largest shrunk negative deviations in this bucket), Packers strengths, and a ranked nexus (combined advantage).
Sequencing (state-value model): states are (down, distance bucket, field zone, game-state bucket). From matchup-adjusted samples, estimate P(next state | state, family) and immediate reward. Compute state values by backward induction, with terminal values from expected points or a win-probability lookup. For the current state, output a small decision tree: for each first-down family, outcome buckets (loss or no gain, 1-3, 4-6, 7-9, 10+ or explosive) with probabilities, the best next-down family from each resulting state, and the value of the sequence. Label it: historically effective in this state, not causal.
Set-up effects (for example, a first-down run makes play action work) are not assumed. Test them: add the previous play’s family as a feature controlling for current state, and display a sequencing effect only if its interval excludes zero on held-out data. Default off. Play-action analysis requires the FTN flag.
14. Fourth-down module (build late; most complex)
Options: go for it, punt, field goal.
• Win-probability function for hypothetical states: train a calibrated gradient-boosted WP model from play-by-play (score differential, seconds remaining, yardline_100, down, distance, timeouts, possession, second-half kickoff recipient; target: eventual win). Check calibration and compare with the nflfastR wp column.
• Go: P(convert) from matchup-adjusted historical conversion by distance and zone, then WP after success vs failure.
• Field goal: make probability by distance (league, with a shrunk kicker adjustment) and weather and wind.
• Punt: expected net field-position distribution, then WP.
Output WP per option with intervals, plus the Packers’ historical behavior. Flag a clear decision only when intervals separate.
15. Replay evaluation harness (same code path as live)
ReplayPlayFeed iterates a historical game play by play. For each play:
1.  Build a PreSnapState from decision-time fields only.
2.  Call the same engine functions the UI calls, with profiles built as of before this game (strictly earlier games only; assert max game_date in training is earlier than the game’s kickoff date).
3.  Write the output to a JSONL log with timestamp and code version hash.
4.  Only then call reveal() to unseal the outcome object.
5.  Score.
Leakage guards (structural, not prompt-based): engine functions accept only PreSnapState. Outcome fields (play_type, yards_gained, epa, wpa, success, result and similar) live only in the sealed Outcome object. A unit test fails if the engine touches a forbidden column. A second test fails if training data includes the target game or any later game.
Scoring per play and in aggregate:
• Would: top-1 accuracy, log loss, Brier by family vs baselines A and B, calibration curve.
• EOR: calibration, High vs Low lift, Brier vs baseline.
• Could: follow vs not-follow comparison within the same situation bucket (descriptive, with bootstrap intervals and an explicit selection-bias note). Also realized EPA of the recommended family vs the actual call across plays flagged as value gaps, aggregated over many games.
Backtest runner: walk forward week by week over the previous 2-3 seasons, rebuilding as-of profiles each week. Hold out the last N weeks (default 4) that are never used for tuning. Produce a learning-curve chart (error vs baseline by week) and a scorecard (markdown plus PNG charts). Keep iteration_log.csv with version, change, reason, and holdout metrics before and after. Do not tune on a single game. Change the method only when the improvement appears across many games.
Be honest in the scorecard: one game is about 130 plays and only a handful of explosives, so a single-game replay is an illustration, not proof. Quality of the Could recommendations can only be judged in aggregate.
Performance: backtests make 100k+ queries. Precompute and cache profile tables and bootstrap summaries per as-of week in DuckDB or parquet. Target under 5 ms per warm query.
16. UI
Persistent Context Bar on every page: matchup, home/away/neutral, roof, surface, temperature, wind, precipitation, both injury lists (editable), and both coaching staffs with verification status.
Pages:
• Pregame: recipe, possessions, weakness map, explosive windows, 4th-down guide.
• Situation: inputs plus Would, Could, Verdict, EOR, sequencing.
• Replay: pick a game, step or autoplay, outcome revealed only after the log is written, running scorecard.
• Backtest: charts and scorecard.
• Credits.
Every figure shows n and an interval. Label recommendations: Recommended based on history. Footer disclaimers and attribution on every page.
16.1 Live State Console
The analyst types the exact game state and gets the full Would, Could, Verdict, EOR, and 4th-down output immediately, with context applied.
• Fields: quarter, clock, down, distance, yard line (side of field and number), score for both teams, timeouts for both teams, possession, and in-game injury toggles for both teams. Optional post-personnel mode adds formation and personnel.
• Shorthand parser (deterministic, no LLM): accepts strings such as 3rd & 5, GB 39, Q3 6:12, up 3, TO 2-3 and fills the fields. Show the parsed fields for confirmation and highlight anything ambiguous. Unit-test it with a table of example strings.
• Speed and flow: warm updates in under 200 ms. Keyboard-first: Enter submits. A Next Play control takes the result (family and yards gained, turnover, penalty, or score) and advances down, distance, yard line, clock, and score using simple rules the user can override.
• Output: the panels from section 13, plus an echo of the parsed state and the data version used.
• Saved states: save and load named states as JSON so the analyst can build a library of scenarios.
• The Context Bar stays visible, and injury toggles recompute everything immediately.
16.2 Replay Director (agent-controllable, side by side)
After the real game, replay it play by play with the tool’s pre-snap read beside what actually happened, at a pace suited