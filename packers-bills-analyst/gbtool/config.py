from __future__ import annotations

from copy import deepcopy
from pathlib import Path

import yaml


DEFAULTS = {
    "season": 2026,
    "week": 1,
    "focus_team": "GB",
    "matchup": {"offense": "GB", "defense": "BUF"},
    "data": {"raw_dir": "data/raw", "cache_dir": "data/cache", "log_dir": "data/logs", "seasons_back": 3},
    "ftn": {"enabled": True},
    "weather": {"fetch": False},
    "plays": {
        "explosive_pass_yards": 20,
        "explosive_run_yards": 10,
        "garbage_time": {"enabled": True, "wp_low": 0.05, "wp_high": 0.95},
    },
    "recency": {"half_life_games": 8, "current_season_boost": 1.25, "regime_change_multiplier": 0.15},
    "thresholds": {
        "min_n_eff_team": 30,
        "min_n_league": 250,
        "late_q4_seconds": 300,
        "end_of_half_seconds": 120,
        "low_confidence_neff": 30,
    },
    "matchup_engine": {"a_off": 0.5, "a_def": 0.5},
    "defense_style": {
        "enabled": True,
        "ridge_alpha": 30.0,
        "min_training_rows": 300,
        "min_charted_plays": 30,
        "min_charted_games": 2,
    },
    "bootstrap": {"draws": 500, "interval": 0.8, "seed": 7},
    "objective": {"wpa_on_late_q4": True, "wpa_switch_wp_low": 0.2, "wpa_switch_wp_high": 0.8},
    "would": {"k": 80, "min_n_league": 100, "min_n_team": 15},
    "value_gap_epa": 0.05,
    "value_gap_min_prob": 0.8,
    "value_gap_wpa": 0.02,
    "verdict": {"aligned_probability": 0.8},
    "backtest": {"holdout_weeks": 4},
    "staff_verification": {"required": True, "stamp_max_age_days": 7},
    "api": {"host": "127.0.0.1", "port": 8000},
}


def _merge(dst: dict, src: dict) -> dict:
    for k, v in src.items():
        if isinstance(v, dict) and isinstance(dst.get(k), dict):
            _merge(dst[k], v)
        else:
            dst[k] = v
    return dst


def load_config(path: str | Path | None = None, overrides: dict | None = None) -> dict:
    cfg = deepcopy(DEFAULTS)
    if path:
        p = Path(path)
        if not p.is_absolute():
            p = Path.cwd() / p
        if p.exists():
            _merge(cfg, yaml.safe_load(p.read_text()) or {})
    else:
        p = Path.cwd() / "config.yaml"
        if p.exists():
            _merge(cfg, yaml.safe_load(p.read_text()) or {})
    if overrides:
        _merge(cfg, overrides)
    return cfg


def resolve_path(cfg: dict, value: str | Path) -> Path:
    p = Path(value).expanduser()
    if p.is_absolute():
        return p
    return Path.cwd() / p
