import pytest

from gbtool.console.parser import parse_shorthand


def test_spec_example():
    r = parse_shorthand("3rd & 5, GB 39, Q3 6:12, up 3, TO 2-3", "GB", "BUF")
    f = r.fields
    assert (f["down"], f["ydstogo"]) == (3, 5)
    assert f["yardline_100"] == 61  # own 39
    assert f["qtr"] == 3 and f["clock_seconds_in_quarter"] == 372
    assert f["score_differential"] == 3
    assert (f["posteam_timeouts_remaining"], f["defteam_timeouts_remaining"]) == (2, 3)
    assert f["game_seconds_remaining"] == 900 + 372
    assert f["half_seconds_remaining"] == 372
    assert r.ambiguous == [] and r.missing == []


@pytest.mark.parametrize(
    "text,key,val",
    [
        ("4th and 1", "ydstogo", 1),
        ("2nd & 10", "down", 2),
        ("3&7", "ydstogo", 7),
        ("1st & goal, BUF 4", "ydstogo", 4),
        ("down 7", "score_differential", -7),
        ("trailing by 3", "score_differential", -3),
        ("tied", "score_differential", 0),
        ("up 14", "score_differential", 14),
        ("Q1 15:00", "qtr", 1),
        ("4th quarter 2:00", "qtr", 4),
        ("OT 10:00", "qtr", 5),
        ("BUF 35", "yardline_100", 35),
        ("GB 20", "yardline_100", 80),
        ("midfield", "yardline_100", 50),
        ("own 25", "yardline_100", 75),
        ("opp 30", "yardline_100", 30),
    ],
)
def test_individual_fields(text, key, val):
    r = parse_shorthand(text, "GB", "BUF")
    assert r.fields[key] == val


def test_second_half_clock():
    f = parse_shorthand("Q4 2:00", "GB", "BUF").fields
    assert f["game_seconds_remaining"] == 120 and f["half_seconds_remaining"] == 120
    f = parse_shorthand("Q2 2:00", "GB", "BUF").fields
    assert f["game_seconds_remaining"] == 2 * 900 + 120 and f["half_seconds_remaining"] == 120


def test_ambiguity_is_highlighted():
    assert parse_shorthand("3rd & 5, CHI 39", "GB", "BUF").ambiguous  # neither team has the ball side
    assert parse_shorthand("3rd & 5, GB 39").ambiguous  # possession unknown
    assert parse_shorthand("3rd & 5 banana").ambiguous  # unparsed text
    assert "yard line" in parse_shorthand("3rd & 5, Q3 6:12", "GB", "BUF").missing
