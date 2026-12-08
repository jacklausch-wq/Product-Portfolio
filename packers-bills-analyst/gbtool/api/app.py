"""Local engine API (FastAPI). Local only: bind to 127.0.0.1. Control API documented in docs/CONTROL_API.md.
NOTE: this module was written without FastAPI installed in the authoring sandbox, so it has NOT been run.
First task for the agent: install deps, run `python -m gbtool serve`, and smoke-test every route."""

from __future__ import annotations

import asyncio
from pathlib import Path

from fastapi import Body, FastAPI, HTTPException
from fastapi.responses import FileResponse

from gbtool.coaches import gate as staff_gate
from gbtool.coaches.registry import load_staff
from gbtool.config import resolve_path
from gbtool.console.parser import parse_shorthand
from gbtool.replay.director import ReplayDirector
from gbtool.replay.feed import ReplayLogger
from gbtool.replay.state import PreSnapState
from gbtool import runtime

STATIC = Path(__file__).resolve().parents[1] / "ui" / "static"


def create_app(cfg: dict, allow_unverified: bool = False) -> FastAPI:
    app = FastAPI(title="gbtool engine API (local)")
    S: dict = {
        "cfg": cfg, "engine": None, "ctx": None, "gate": None,
        "director": None, "task": None, "historical_pbp": None,
        "game_summary_table": None,
    }
    app.state.S = S

    def _historical_pbp():
        if S["historical_pbp"] is None:
            S["historical_pbp"] = runtime.nv.load_cached_seasons(cfg, "pbp", runtime.nv.season_list(cfg))
        return S["historical_pbp"]

    def _ensure(game_id: str | None = None):
        if S["engine"] is not None and (game_id is None or S["ctx"].game_id == game_id):
            return
        try:
            selector = runtime.load_selector(cfg)
            ctx = runtime.resolve_context(cfg, selector, game_id)
            staff = load_staff(resolve_path(cfg, "coaches/staff.csv"))
            stamps = staff_gate.load_stamps(resolve_path(cfg, "coaches/stamps.json"))
            result = staff_gate.verify_game(ctx, staff, stamps, cfg, allow_unverified=allow_unverified)
            if cfg["staff_verification"]["required"]:
                staff_gate.require_verified(result, allow_unverified)
        except staff_gate.StaffGateError as e:
            raise HTTPException(status_code=409, detail={"error": "staff_gate_blocked", "message": str(e)})
        except FileNotFoundError as e:
            raise HTTPException(status_code=503, detail=f"data not ingested/built yet: {e}")
        S["ctx"], S["gate"] = ctx, result
        S["engine"] = runtime.build_engine(cfg, ctx)
        S["selector"] = selector

    @app.get("/health")
    def health():
        return {"ok": True}

    @app.get("/credits")
    def credits():
        return {
            "data": [
                {"provider": "nflverse", "license": "CC-BY 4.0"},
                {
                    "provider": "FTN Data via nflverse",
                    "license": "CC-BY-SA 4.0",
                    "enabled": bool(cfg.get("ftn", {}).get("enabled", True)),
                },
            ],
            "project": "Independent project, not affiliated with or endorsed by the NFL or any team.",
            "notice": "Raw datasets are fetched locally and are not included in this application.",
        }

    @app.get("/context")
    def context(game_id: str | None = None):
        _ensure(game_id)
        return {
            "context": {k: str(v) for k, v in S["ctx"].__dict__.items()},
            "staff": S["gate"].to_dict(),
            "data_version": S["engine"].data_version,
            "code_hash": S["engine"].code_hash,
            "footer": "Independent project, not affiliated with or endorsed by the NFL or any team.",
        }

    @app.post("/parse")
    def parse(body: dict = Body(...)):
        r = parse_shorthand(body["text"], body.get("posteam"), body.get("defteam"))
        return {"fields": r.fields, "ambiguous": r.ambiguous, "missing": r.missing, "echo": r.echo()}

    @app.post("/situation")
    def situation(body: dict = Body(...)):
        _ensure()
        ctx = S["ctx"]
        fields = dict(body.get("fields") or {})
        if body.get("shorthand"):
            parsed = parse_shorthand(
                body["shorthand"],
                fields.get("posteam", cfg["matchup"]["offense"]),
                fields.get("defteam", cfg["matchup"]["defense"]),
            )
            fields = {**parsed.fields, **fields}
        fields.setdefault("posteam", cfg["matchup"]["offense"])
        fields.setdefault("defteam", cfg["matchup"]["defense"])
        for k in ("clock_seconds_in_quarter", "ball_on_side", "ball_on_yard", "goal_to_go"):
            fields.pop(k, None)
        for k in (
            "ydstogo",
            "yardline_100",
            "down",
            "qtr",
            "score_differential",
            "game_seconds_remaining",
            "half_seconds_remaining",
        ):
            if k not in fields:
                raise HTTPException(status_code=422, detail=f"missing field: {k}")
        fields.setdefault("home_team", ctx.home_team)
        fields.setdefault("roof", ctx.roof)
        fields.setdefault("surface", ctx.surface)
        state = PreSnapState(**fields)
        return S["engine"].analyze(state, draws=body.get("draws"), staff_status=S["gate"].status.value)

    @app.post("/game-summary")
    def game_summary(body: dict = Body(default={})):
        _ensure()
        from gbtool.engine.game_summary import game_outlook, team_game_table

        try:
            if S["game_summary_table"] is None:
                S["game_summary_table"] = team_game_table(_historical_pbp(), S["ctx"].as_of)
            return game_outlook(
                _historical_pbp(),
                body.get("home_team", S["ctx"].home_team),
                body.get("away_team", S["ctx"].away_team),
                S["ctx"].as_of,
                prepared_games=S["game_summary_table"],
                season=int(S["ctx"].season),
            )
        except (ValueError, FileNotFoundError) as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    @app.post("/field-goal")
    def field_goal(body: dict = Body(...)):
        _ensure()
        from gbtool.engine.game_summary import field_goal_estimate

        try:
            return field_goal_estimate(
                _historical_pbp(),
                body["team"],
                body["opponent"],
                body["yardline_100"],
                S["ctx"].as_of,
                body.get("kick_distance"),
            )
        except (KeyError, TypeError, ValueError, FileNotFoundError) as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    # ---------------- Replay Director control API (docs/CONTROL_API.md)
    def _director() -> ReplayDirector:
        if S["director"] is None:
            raise HTTPException(status_code=409, detail="POST /replay/load first")
        return S["director"]

    async def _autoplay():
        d = S["director"]
        while d.s.playing and d.s.index < len(d.feed) - 1:
            d.step(1)
            if d.should_auto_pause():
                d.s.playing = False
                break
            await asyncio.sleep(d.s.seconds_per_play / d.s.speed)
        d.s.playing = False

    @app.post("/replay/load")
    def replay_load(body: dict = Body(...)):
        game_id = body["game_id"]
        _ensure(game_id)
        ctx = S["ctx"]
        pbp = runtime.nv.load_cached(cfg, "pbp", ctx.season)
        game = pbp[pbp["game_id"] == game_id]
        if game.empty:
            raise HTTPException(status_code=404, detail="game not in cached play-by-play (CSV import: TODO)")
        log_dir = resolve_path(cfg, cfg["data"]["log_dir"])
        eng, status = S["engine"], S["gate"].status.value

        def analyze_presnap(st):
            return eng.analyze(st, staff_status=status)

        def logger_factory(gid):
            return ReplayLogger(log_dir / f"replay_{gid}.jsonl", eng.code_hash, status)

        S["director"] = ReplayDirector(analyze_presnap, logger_factory)
        return S["director"].load(game, body.get("offense", cfg["focus_team"]), game_id)

    @app.post("/replay/play")
    async def replay_play():
        d = _director()
        d.play()
        if S["task"] is None or S["task"].done():
            S["task"] = asyncio.create_task(_autoplay())
        return d.state()

    @app.post("/replay/pause")
    def replay_pause():
        return _director().pause()

    @app.post("/replay/step")
    def replay_step(body: dict = Body(default={"delta": 1})):
        return _director().step(int(body.get("delta", 1)))

    @app.post("/replay/seek")
    def replay_seek(body: dict = Body(...)):
        return _director().seek(int(body["index"]))

    @app.post("/replay/set_pace")
    def replay_pace(body: dict = Body(...)):
        return _director().set_pace(body.get("seconds_per_play"), body.get("speed"), body.get("hold_seconds"))

    @app.get("/replay/state")
    def replay_state():
        return _director().state()

    @app.get("/")
    def index():
        return FileResponse(
            STATIC / "index.html",
            headers={"Cache-Control": "no-store, no-cache, must-revalidate, max-age=0"},
        )

    return app
