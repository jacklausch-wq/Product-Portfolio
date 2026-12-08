# Football Analyst Support Tool

A local, deterministic historical decision-support tool for football analysts. It compares the selected offense's usual calls with historical matchup value estimates against the selected defense. It does not predict game outcomes or claim that a recommendation is optimal.

## Setup

Python 3.11+ is required.

On macOS, double-click `Launch.command` to create the local environment, run the required data verification, and start the app. The first launch needs internet access to install the pinned packages and, after you review the verification report, to pull nflverse data. The app and its analysis server bind to your computer only.

The local screen provides editable home and away teams and scores, possession, quarter clock, down and distance, timeouts, optional weather and surface, and a clickable field for ball placement. WOULD uses the selected offense's own play history. COULD combines that offense's outcomes with the selected defense's own results allowed. Sack and scramble overhead also uses those teams' dropback history. When detailed team samples are sparse, estimates roll up to broader situations within those same teams; the engine does not fill gaps with league averages. The league play-mix baseline is used only in historical scorecards for comparison. When prior FTN charting is available, the matchup also shows the defense's blitz, heavy-box, and pass-rusher tendencies and may add a style adjustment. Coverage labels such as man or zone are not available in the cached charting fields. The full-game outlook shows historical matchup ranges for possessions, passing and rushing yards, turnovers, sacks, penalties, and kickoff/punt return yards. A field-goal panel estimates make chance from the selected field position and kick distance using team history and the opponent's block history.

These are historical estimates, not a full-game simulator. This does not establish predictive reliability. Verified injuries, player availability, and team-specific venue/weather effects are not yet applied. Field-goal estimates are distance-based; they do not identify a current kicker or adjust for weather.

Outcome windows are personnel-season specific: COULD success, yardage, defensive style, big-play estimates, and the full-game outlook use only completed games from the selected season before the matchup. WOULD can use older team play-calling history, with the current season weighted 4× before recency decay. The current 2026 Packers walk-forward report is in [`outputs/Packers team-specific engine assessment 2026 Week 3 onward.md`](outputs/Packers%20team-specific%20engine%20assessment%202026%20Week%203%20onward.md); across 943 plays, top-two WOULD coverage was 70.7%, while the season-only COULD style adjustment showed no clear improvement. The staff verification gate uses a dated, source-backed registry; staff names are not model inputs.

```sh
python -m venv .venv
source .venv/bin/activate
pip install -e '.[dev]'
```

Review `config.yaml`, then run the nflverse verification pass before ingesting data:

```sh
python -m gbtool verify-data
python -m gbtool ingest
python -m gbtool build
python -m gbtool serve
```

In the `Product-Portfolio` repository, this project belongs in its own `packers-bills-analyst/` folder alongside the other products. GitHub Pages can serve the static page but cannot run the Python analysis service or use its local data cache; the local launcher is the functional version.

Data pulls are cached locally under `data/raw` as immutable timestamped parquet files. `data/raw/manifest.json` records the source, time, row count, and SHA-256 for each pull. Betting-derived fields are dropped at ingest and again during feature preparation. FTN charting is enabled by default; the core can run without it.

## Important limits

The tool describes historical patterns. Public data cannot see personnel, game plan, or film. Every recommendation should be interpreted with its sample size and uncertainty interval. Replay is an illustration; aggregate held-out evaluation is the meaningful test.

Footer: Independent project, not affiliated with or endorsed by the NFL or any team. Data: nflverse (CC-BY 4.0); FTN charting is CC-BY-SA 4.0 and requires attribution.
