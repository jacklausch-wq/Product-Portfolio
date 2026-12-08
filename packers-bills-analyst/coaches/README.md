# Coaching registry notes

`staff.csv` contains the coaching information supplied by the user on 2026-12-08. These rows are
marked `verified=false`; they are available for review, but do not satisfy the app's staff-verification
gate. `source_url` records that provenance instead of suggesting that a public source was independently
checked.

## Coverage and gaps

- The supplied list covers Arizona, the Rams, San Francisco, and Seattle for 2024–2026, plus the
  specific midseason changes listed for the Jets (2024), Saints (2024), Bears (2024), Titans (2025),
  Giants (2025), and Chargers (2026).
- The source did not provide special teams coordinator (STC) names or play-caller confirmation. Those
  fields are intentionally left unresolved; the current staff gate will continue to flag these teams.
- San Francisco's 2024 coordinator entries were described as “Confirmed in 2025–2026” and
  “Pre-2025 staff,” not as names. They were not entered as people, so that season remains incomplete.
- The Giants' defensive coordinator handoff is recorded as Week 13 because the supplied note says
  Bowen left two weeks after Daboll. Please review that effective week before confirming the registry.
- The 2026 end weeks for season-long entries are set to Week 18 as a season range. The Chargers' Mike
  McDaniel row ends at Week 13, matching the supplied firing timing; his replacement was not supplied.

To clear the gate, add missing role names, provide source links, run the game's source check, then
confirm the staff for that game. Do not change `verified` to true merely to bypass that process.
