"""nflverse ingest (spec section 5). nflverse is NOT a REST API: it is open datasets published as
GitHub releases plus helper packages. Access path order: nflreadpy -> nfl_data_py -> direct parquet.

Raw files are never mutated: each pull writes a NEW timestamped parquet and appends to manifest.json.
Betting-derived columns are stripped on every read (see drop_betting_columns), never used anywhere.

NOTE for the coding agent: the direct-download URL patterns and the helper-package function names
below are written from memory. The first task is `python -m gbtool verify-data`, which confirms what
actually works and lists real column names. Fix this file to match reality, do not guess.
"""

from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

RELEASE_BASE = "https://github.com/nflverse/nflverse-data/releases/download"

# dataset -> (release tag, filename pattern, per_season)
DIRECT = {
    "pbp": ("pbp", "play_by_play_{season}.parquet", True),
    "schedules": ("schedules", "games.parquet", False),
    "injuries": ("injuries", "injuries_{season}.parquet", True),
    "rosters": ("rosters", "roster_{season}.parquet", True),
    "depth_charts": ("depth_charts", "depth_charts_{season}.parquet", True),
    "snap_counts": ("snap_counts", "snap_counts_{season}.parquet", True),
    "participation": ("pbp_participation", "pbp_participation_{season}.parquet", True),
    "ftn": ("ftn_charting", "ftn_charting_{season}.parquet", True),
}
DATASETS = list(DIRECT)

# Columns derived from betting lines. Never features, never outputs.
BETTING_RE = re.compile(r"vegas|spread|moneyline|_odds$|^total_line$|^over_odds$|^under_odds$", re.I)


def drop_betting_columns(df: pd.DataFrame) -> pd.DataFrame:
    bad = [c for c in df.columns if BETTING_RE.search(c)]
    return df.drop(columns=bad)


def detect_access_path() -> str:
    for mod, name in (("nflreadpy", "nflreadpy"), ("nfl_data_py", "nfl_data_py")):
        try:
            __import__(mod)
            return name
        except Exception:
            continue
    return "direct"


def _to_pandas(obj) -> pd.DataFrame:
    return obj.to_pandas() if hasattr(obj, "to_pandas") else pd.DataFrame(obj)


def _pull_nflreadpy(dataset: str, season: int | None) -> pd.DataFrame:
    import nflreadpy as nfl

    fn = {
        "pbp": lambda: nfl.load_pbp([season]),
        "schedules": lambda: nfl.load_schedules(),
        "injuries": lambda: nfl.load_injuries([season]),
        "rosters": lambda: nfl.load_rosters([season]),
        "depth_charts": lambda: nfl.load_depth_charts([season]),
        "snap_counts": lambda: nfl.load_snap_counts([season]),
        "participation": lambda: nfl.load_participation([season]),
        "ftn": lambda: nfl.load_ftn_charting([season]),
    }[dataset]
    return _to_pandas(fn())


def _pull_nfl_data_py(dataset: str, season: int | None) -> pd.DataFrame:
    import nfl_data_py as nfl

    fn = {
        "pbp": lambda: nfl.import_pbp_data([season]),
        "schedules": lambda: nfl.import_schedules(list(range(1999, (season or 2026) + 1))),
        "injuries": lambda: nfl.import_injuries([season]),
        "rosters": lambda: nfl.import_weekly_rosters([season]),
        "depth_charts": lambda: nfl.import_depth_charts([season]),
        "snap_counts": lambda: nfl.import_snap_counts([season]),
        "participation": lambda: nfl.import_participation_data([season]),
        "ftn": lambda: nfl.import_ftn_data([season]),
    }[dataset]
    return _to_pandas(fn())


def _pull_direct(dataset: str, season: int | None) -> pd.DataFrame:
    tag, pattern, _ = DIRECT[dataset]
    url = f"{RELEASE_BASE}/{tag}/{pattern.format(season=season)}"
    return pd.read_parquet(url)  # needs pyarrow + network


def pull(dataset: str, season: int | None, path: str | None = None) -> tuple[pd.DataFrame, str]:
    """Pull one dataset using the first access path that works. Returns (df, source_name)."""
    order = [path] if path else [detect_access_path(), "nfl_data_py", "direct"]
    last_err = None
    for src in dict.fromkeys(order):
        try:
            fn = {"nflreadpy": _pull_nflreadpy, "nfl_data_py": _pull_nfl_data_py, "direct": _pull_direct}[src]
            return fn(dataset, season), src
        except Exception as e:  # keep trying the next path
            last_err = e
    raise RuntimeError(f"all access paths failed for {dataset} {season}: {last_err}")


# ---------------------------------------------------------------- cache + manifest


def _raw_dir(cfg: dict) -> Path:
    from gbtool.config import resolve_path

    d = resolve_path(cfg, cfg["data"]["raw_dir"])
    d.mkdir(parents=True, exist_ok=True)
    return d


def _manifest_path(cfg: dict) -> Path:
    return _raw_dir(cfg) / "manifest.json"


def read_manifest(cfg: dict) -> list[dict]:
    p = _manifest_path(cfg)
    return json.loads(p.read_text()) if p.exists() else []


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def write_raw(cfg: dict, dataset: str, season: int | None, df: pd.DataFrame, source: str) -> dict:
    ts = datetime.now(timezone.utc)
    stamp = ts.strftime("%Y%m%dT%H%M%S%fZ")
    name = f"{dataset}_{season if season is not None else 'all'}__{stamp}.parquet"
    path = _raw_dir(cfg) / name
    df.to_parquet(path, index=False)  # new file every pull: raw files are never mutated
    entry = {
        "dataset": dataset,
        "season": season,
        "source": source,
        "pulled_at": ts.isoformat(),
        "rows": int(len(df)),
        "sha256": _sha256(path),
        "file": name,
    }
    manifest = read_manifest(cfg)
    manifest.append(entry)
    target = _manifest_path(cfg)
    temporary = target.with_suffix(".json.tmp")
    temporary.write_text(json.dumps(manifest, indent=2))
    temporary.replace(target)
    return entry


def latest_entry(cfg: dict, dataset: str, season: int | None) -> dict | None:
    rows = [m for m in read_manifest(cfg) if m["dataset"] == dataset and m["season"] == season]
    return max(rows, key=lambda m: m["pulled_at"]) if rows else None


def load_cached(cfg: dict, dataset: str, season: int | None = None) -> pd.DataFrame:
    """Read the latest cached raw pull. Betting columns are always dropped."""
    e = latest_entry(cfg, dataset, season)
    if e is None:
        raise FileNotFoundError(f"no cached {dataset} for season {season}; run `python -m gbtool ingest`")
    return drop_betting_columns(pd.read_parquet(_raw_dir(cfg) / e["file"]))


def load_cached_seasons(cfg: dict, dataset: str, seasons: list[int]) -> pd.DataFrame:
    frames = [load_cached(cfg, dataset, s) for s in seasons]
    return pd.concat(frames, ignore_index=True)


def season_list(cfg: dict) -> list[int]:
    cur, back = int(cfg["season"]), int(cfg["data"]["seasons_back"])
    return list(range(cur - back, cur + 1))


def ingest(
    cfg: dict, datasets: list[str] | None = None, refresh_current: bool = True, path: str | None = None
) -> list[dict]:
    """Network step. Pull and cache requested datasets for the configured seasons."""
    wanted = datasets or [d for d in DATASETS if d != "ftn" or cfg["ftn"]["enabled"]]
    cur = int(cfg["season"])
    out = []
    for ds in wanted:
        per_season = DIRECT[ds][2]
        for s in season_list(cfg) if per_season else [None]:
            have = latest_entry(cfg, ds, s)
            if have and not (refresh_current and (s == cur or s is None)):
                continue
            try:
                df, src = pull(ds, s, path)
            except RuntimeError as exc:
                # nflverse publishes participation for the current season only after the
                # postseason. A 404 here means “not released yet”, not a broken ingest.
                if ds == "participation" and s == cur and "404" in str(exc):
                    out.append(
                        {
                            "dataset": ds,
                            "season": s,
                            "status": "unavailable",
                            "reason": "nflverse participation data is published after the postseason",
                        }
                    )
                    continue
                raise
            out.append(write_raw(cfg, ds, s, df, src))
    return out
