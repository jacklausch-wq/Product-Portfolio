"""Glue: build the analysis cache from raw pulls, and construct an Engine for a game context."""

from __future__ import annotations

import pandas as pd

from gbtool.config import resolve_path
from gbtool.engine.engine import Engine
from gbtool.features.plays import prepare_plays
from gbtool.ingest import nflverse as nv
from gbtool.schedule import GameContext, GameSelector, filter_as_of


def build_cache(cfg: dict) -> dict:
    """Prepare plays + dropbacks from cached raw pbp and write them as parquet under data/cache."""
    pbp = nv.load_cached_seasons(cfg, "pbp", nv.season_list(cfg))
    plays, db = prepare_plays(pbp, cfg)
    d = resolve_path(cfg, cfg["data"]["cache_dir"])
    d.mkdir(parents=True, exist_ok=True)
    plays.to_parquet(d / "plays.parquet", index=False)
    db.to_parquet(d / "dropbacks.parquet", index=False)
    stamp = {
        "built_at": pd.Timestamp.utcnow().isoformat(),
        "plays": len(plays),
        "dropbacks": len(db),
        "raw_manifest_rows": len(nv.read_manifest(cfg)),
    }
    (d / "cache_manifest.json").write_text(pd.Series(stamp).to_json())
    return stamp


def load_prepared(cfg: dict) -> tuple[pd.DataFrame, pd.DataFrame]:
    d = resolve_path(cfg, cfg["data"]["cache_dir"])
    return pd.read_parquet(d / "plays.parquet"), pd.read_parquet(d / "dropbacks.parquet")


def load_ftn_if_available(cfg: dict) -> pd.DataFrame | None:
    """Load cached FTN charting only when enabled and present; the core still works without it."""
    if not cfg.get("ftn", {}).get("enabled", True):
        return None
    frames = []
    for season in nv.season_list(cfg):
        if nv.latest_entry(cfg, "ftn", season) is not None:
            frames.append(nv.load_cached(cfg, "ftn", season))
    return pd.concat(frames, ignore_index=True) if frames else None


def load_selector(cfg: dict) -> GameSelector:
    return GameSelector(nv.load_cached(cfg, "schedules", None))


def resolve_context(cfg: dict, selector: GameSelector, game_id: str | None = None) -> GameContext:
    focus = cfg["focus_team"]
    gid = game_id or selector.next_game(focus, int(cfg["season"]))
    if gid is None:
        raise RuntimeError(f"no upcoming game found for {focus} in {cfg['season']}; pass --game")
    return selector.context_for(gid, focus)


def build_engine(
    cfg: dict,
    ctx: GameContext,
    plays: pd.DataFrame | None = None,
    dropbacks: pd.DataFrame | None = None,
    ftn: pd.DataFrame | None = None,
) -> Engine:
    if plays is None or dropbacks is None:
        plays, dropbacks = load_prepared(cfg)
    p, db = filter_as_of(plays, ctx), filter_as_of(dropbacks, ctx)
    if ftn is None:
        ftn = load_ftn_if_available(cfg)
    if ftn is not None and not ftn.empty:
        dates = plays[["game_id", "game_date"]].drop_duplicates("game_id")
        ftn = ftn.merge(
            dates,
            left_on="nflverse_game_id",
            right_on="game_id",
            how="inner",
            validate="many_to_one",
        )
        ftn = filter_as_of(ftn, ctx)
    ver = f"as_of={ctx.as_of.date()};plays={len(p)}"
    return Engine(p, db, cfg, ctx, current_season=ctx.season, data_version=ver, context=ctx, ftn=ftn)
