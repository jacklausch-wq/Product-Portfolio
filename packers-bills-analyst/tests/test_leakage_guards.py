import pandas as pd
import pytest

from gbtool.replay.state import FORBIDDEN_COLUMNS, PreSnapState, require_presnap
from gbtool.schedule import LeakageError, assert_as_of


def _state():
    return PreSnapState(
        posteam="GB",
        defteam="BUF",
        qtr=1,
        down=1,
        ydstogo=10,
        yardline_100=75,
        game_seconds_remaining=900,
        half_seconds_remaining=1800,
        score_differential=0,
    )


def test_presnap_state_contains_no_outcome_columns():
    assert not (set(PreSnapState.__dataclass_fields__) & FORBIDDEN_COLUMNS)
    source = pd.Series(
        {
            "posteam": "GB",
            "defteam": "BUF",
            "qtr": 1,
            "down": 1,
            "ydstogo": 10,
            "yardline_100": 75,
            "game_seconds_remaining": 900,
            "half_seconds_remaining": 1800,
            "score_differential": 0,
            "play_type": "pass",
            "epa": 4.2,
        }
    )
    state = PreSnapState.from_row(source)
    assert not (set(state.to_dict()) & FORBIDDEN_COLUMNS)


def test_engine_guard_rejects_raw_rows_and_dataframe_extras():
    @require_presnap
    def endpoint(state, extra=None):
        return True

    assert endpoint(_state())
    with pytest.raises(TypeError):
        endpoint(pd.Series({"down": 1}))
    with pytest.raises(TypeError):
        endpoint(_state(), pd.DataFrame({"epa": [1.0]}))


def test_as_of_cutoff_rejects_same_day_and_later_training_rows():
    data = pd.DataFrame({"game_date": ["2025-09-01", "2025-09-07"]})
    with pytest.raises(LeakageError):
        assert_as_of(data, pd.Timestamp("2025-09-07"))
    assert_as_of(data.iloc[:1], pd.Timestamp("2025-09-07"))
