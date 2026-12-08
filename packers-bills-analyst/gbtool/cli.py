"""One CLI: python -m gbtool {ingest,verify-data,build,serve,replay,backtest,coaches,parse}."""

from __future__ import annotations

import argparse
import json
import sys

from gbtool.config import load_config, resolve_path


def _cmd_ingest(a, cfg):
    from gbtool.ingest import nflverse as nv

    entries = nv.ingest(cfg, a.datasets or None, path=a.path)
    print(json.dumps(entries, indent=2))


def _cmd_verify_data(a, cfg):
    from gbtool.ingest import verify

    rep = verify.run(cfg, a.season)
    out = resolve_path(cfg, "docs/verification_report.json")
    out.write_text(verify.to_json(rep))
    print(f"wrote {out}")
    for ds, e in rep["datasets"].items():
        print(f"{ds:14s} ok={e.get('ok')} rows={e.get('rows')} missing_spec_cols={e.get('spec_columns_missing')}")


def _cmd_build(a, cfg):
    from gbtool import runtime

    print(json.dumps(runtime.build_cache(cfg), indent=2))


def _cmd_serve(a, cfg):
    import uvicorn
    from gbtool.api.app import create_app

    uvicorn.run(
        create_app(cfg, allow_unverified=a.allow_unverified),
        host=a.host or cfg["api"]["host"],
        port=a.port or cfg["api"]["port"],
    )


def _cmd_replay(a, cfg):
    """Headless replay of one game: pre-snap read logged before every reveal; prints the scorecard."""
    from gbtool import runtime
    from gbtool.coaches import gate as sg
    from gbtool.coaches.registry import load_staff
    from gbtool.ingest import nflverse as nv
    from gbtool.replay.feed import ReplayLogger, ReplayPlayFeed, run_replay
    from gbtool.replay.scoring import Scorecard

    sel = runtime.load_selector(cfg)
    ctx = runtime.resolve_context(cfg, sel, a.game)
    staff = load_staff(resolve_path(cfg, "coaches/staff.csv"))
    res = sg.verify_game(
        ctx, staff, sg.load_stamps(resolve_path(cfg, "coaches/stamps.json")), cfg, allow_unverified=a.allow_unverified
    )
    if cfg["staff_verification"]["required"]:
        sg.require_verified(res, a.allow_unverified)
    eng = runtime.build_engine(cfg, ctx)
    pbp = nv.load_cached(cfg, "pbp", ctx.season)
    feed = ReplayPlayFeed(pbp[pbp["game_id"] == ctx.game_id], cfg["focus_team"])
    log = ReplayLogger(
        resolve_path(cfg, cfg["data"]["log_dir"]) / f"replay_{ctx.game_id}.jsonl", eng.code_hash, res.status.value
    )
    sc = Scorecard()
    run_replay(feed, lambda st: eng.analyze(st, staff_status=res.status.value), logger=log, scorer=sc)
    print(json.dumps(sc.summary(), indent=2))
    if a.record:
        print("TODO: --record needs the Playwright-driven 1920x1080 recording layout (milestone 7).")


def _cmd_backtest(a, cfg):
    from gbtool import runtime
    from gbtool.replay.backtest import would_backtest

    plays, _ = runtime.load_prepared(cfg)
    seasons = a.seasons or [int(cfg["season"]) - 1]
    res = would_backtest(plays, cfg, seasons)
    print("summary (non-holdout):\n", res["summary"], "\nholdout:\n", res["holdout"])


def _cmd_coaches(a, cfg):
    from gbtool import runtime
    from gbtool.coaches import gate as sg, sources
    from gbtool.coaches.registry import load_staff, missing_rows_report

    sel = runtime.load_selector(cfg)
    ctx = runtime.resolve_context(cfg, sel, a.game)
    staff = load_staff(resolve_path(cfg, "coaches/staff.csv"))
    if a.action == "report":
        rep = missing_rows_report(staff, [ctx.home_team, ctx.away_team], ctx.season, ctx.week)
        print("\n".join(rep) or "no missing rows")
        return
    res = sg.verify_game(ctx, staff, sg.load_stamps(resolve_path(cfg, "coaches/stamps.json")), cfg)
    print(json.dumps(res.to_dict(), indent=2, default=str))
    if a.action == "verify":
        for t, c in res.teams.items():
            print(json.dumps(sources.check_team(t, ctx.season, c.roles), indent=2))
    if a.action == "confirm":
        for t, c in res.teams.items():
            if a.team in (None, t):
                sg.save_stamp(
                    resolve_path(cfg, "coaches/stamps.json"),
                    sg.make_stamp(
                        ctx, t, c.roles, a.by, a.source_url or sources.wikipedia_url(t, ctx.season), a.source_date or ""
                    ),
                )
        print("stamp(s) written; re-run `coaches check`.")


def _cmd_parse(a, cfg):
    from gbtool.console.parser import parse_shorthand

    r = parse_shorthand(a.text, a.pos, a.dfn)
    print(json.dumps({"fields": r.fields, "ambiguous": r.ambiguous, "missing": r.missing}, indent=2))


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="gbtool")
    p.add_argument("--config", default=None)
    sub = p.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("ingest")
    s.add_argument("--datasets", nargs="*")
    s.add_argument("--path", choices=["nflreadpy", "nfl_data_py", "direct"])
    s.set_defaults(fn=_cmd_ingest)
    s = sub.add_parser("verify-data")
    s.add_argument("--season", type=int)
    s.set_defaults(fn=_cmd_verify_data)
    s = sub.add_parser("build")
    s.set_defaults(fn=_cmd_build)
    s = sub.add_parser("serve")
    s.add_argument("--allow-unverified", action="store_true")
    s.add_argument("--host")
    s.add_argument("--port", type=int)
    s.set_defaults(fn=_cmd_serve)
    s = sub.add_parser("replay")
    s.add_argument("--game")
    s.add_argument("--pace", type=float, default=6)
    s.add_argument("--record", action="store_true")
    s.add_argument("--allow-unverified", action="store_true")
    s.set_defaults(fn=_cmd_replay)
    s = sub.add_parser("backtest")
    s.add_argument("--seasons", nargs="*", type=int)
    s.set_defaults(fn=_cmd_backtest)
    s = sub.add_parser("coaches")
    s.add_argument("action", choices=["report", "check", "verify", "confirm"])
    s.add_argument("--game")
    s.add_argument("--team")
    s.add_argument("--by", default="user")
    s.add_argument("--source-url")
    s.add_argument("--source-date")
    s.set_defaults(fn=_cmd_coaches)
    s = sub.add_parser("parse")
    s.add_argument("text")
    s.add_argument("--pos")
    s.add_argument("--dfn")
    s.set_defaults(fn=_cmd_parse)

    a = p.parse_args(argv)
    cfg = load_config(a.config)
    a.fn(a, cfg)
    return 0


if __name__ == "__main__":
    sys.exit(main())
