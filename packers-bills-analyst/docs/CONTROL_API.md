# Replay Director control API

The FastAPI service binds to `127.0.0.1` by default. Start it with `python -m gbtool serve`. These endpoints are local controls; load a game before using playback commands.

## Load a replay

`POST /replay/load`

```json
{"game_id":"2025_01_GB_PHI","offense":"GB"}
```

## Playback controls

- `POST /replay/play` starts autoplay.
- `POST /replay/pause` pauses autoplay.
- `POST /replay/step` accepts `{"delta":1}` or `{"delta":-1}`.
- `POST /replay/seek` accepts `{"index":12}`.
- `POST /replay/set_pace` accepts `seconds_per_play` (4–10), `speed` (minimum 0.1), and `hold_seconds`.
- `GET /replay/state` returns the current state, reveal, and scorecard.

The logger writes each pre-snap analysis before the sealed outcome is revealed. The replay scorecard is descriptive; one game is an illustration, not proof.
