import pandas as pd
import pytest

from gbtool.coaches.gate import StaffGateError, Status, require_verified, verify_game
from gbtool.config import load_config
from gbtool.schedule import GameContext


def test_unverified_staff_blocks_and_explicit_override_is_visible():
    ctx = GameContext(
        game_id="2026_01_GB_BUF",
        focus_team="GB",
        opponent="BUF",
        home_team="GB",
        away_team="BUF",
        season=2026,
        week=1,
        venue="home",
        roof="outdoors",
        surface="grass",
        temp=None,
        wind=None,
        kickoff=pd.Timestamp("2026-09-10"),
        mode="pregame",
    )
    staff = pd.DataFrame(
        columns=["team", "season", "role", "person", "start_week", "end_week", "play_caller", "source_url", "verified"]
    )
    result = verify_game(ctx, staff, [], load_config(), today=pd.Timestamp("2026-09-03"))
    assert result.status == Status.NEEDS_REVIEW
    with pytest.raises(StaffGateError):
        require_verified(result)
    overridden = require_verified(result, allow_unverified=True)
    assert overridden.overridden and overridden.banner == "UNVERIFIED STAFF"
