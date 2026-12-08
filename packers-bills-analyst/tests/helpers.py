from gbtool.config import load_config
from gbtool.features.plays import prepare_plays
from gbtool.engine.engine import Engine
from tests.synth import make_pbp

TEST_OVERRIDES = {
    "season": 2025,
    "thresholds": {"min_n_eff_team": 10, "min_n_league": 100},
    "bootstrap": {"draws": 120},
    "plays": {"garbage_time": {"enabled": False}},
    "would": {"min_n_league": 30},
}


def test_cfg():
    return load_config(overrides=TEST_OVERRIDES)


def prepared(seed=0):
    cfg = test_cfg()
    pbp = make_pbp(seed)
    plays, db = prepare_plays(pbp, cfg)
    return cfg, pbp, plays, db


def engine_as_of(plays, db, cfg, as_of, season=2025):
    p = plays[plays["game_date"] < as_of]
    d = db[db["game_date"] < as_of]
    return Engine(p, d, cfg, as_of, current_season=season)
