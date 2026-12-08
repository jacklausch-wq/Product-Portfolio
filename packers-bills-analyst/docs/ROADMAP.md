# Football Analyst Support Tool todo

## Completed in this update

- [x] Show each play family as “When [offense] uses this call against [defense]”; pair team call rate with matchup success, an 80% success interval, EPA/WPA, explosive and turnover rates, and separate offense/defense samples.
- [x] Add per-team, full-game historical ranges for possessions, passing yards, rushing yards, turnovers, sacks, penalties, and kickoff/punt return yards.
- [x] Add a field-goal panel using the selected field position and editable kick distance, distance-specific team make history, opponent block history, uncertainty, and sample counts.
- [x] Add opponent defensive-style profiles from prior-game FTN charting (blitz rate, heavy-box rate, and pass-rusher count), use a regularized style adjustment in COULD, and expose its sample and per-family effect.
- [x] Compare the defensive-style adjustment with the same walk-forward model without style across 10 Packers games; results are mixed and show no clear overall lift yet.
- [x] Use team-only evidence in WOULD, COULD, sack/scramble overhead, and matchup-relative EOR; when detailed samples are sparse, roll up only to broader samples from those same teams. Keep league play mix as a replay comparator only.
- [x] Re-run the chronological 2026 Week 3 onward assessment for 10 games and 943 eligible plays; record tradeoffs in the team-specific assessment.
- [x] Keep analyses before the selected game's date and label the historical window, matchup blend, and important limits.
- [x] Sync the new interface and APIs to the Desktop app.

## Remaining

- [ ] Add a full-game simulator and compare policy choices across simulated outcomes; the present ranges resample historical games and are not a simulator.
- [ ] Improve penalty-specific matchup adjustments and validate the estimates against held-out games.
- [ ] Validate defensive-style effects across more held-out teams and seasons; charting currently has no man/zone coverage labels.
- [ ] Add current-kicker and weather adjustments to field-goal estimates when reliable inputs are available.
- [ ] Add verified player availability and team-specific weather/venue effects; these are currently shown or noted but are not applied to the numeric estimates.
- [ ] Finish the remaining spec pages, saved states, replay recording/import flow, and Next Play controls.
- [ ] Prepare the project for its eventual addition to Product-Portfolio.
