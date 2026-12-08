"""Deterministic shorthand parser for the Live State Console (spec 16.1). No LLM.

Accepts e.g.:  "3rd & 5, GB 39, Q3 6:12, up 3, TO 2-3"
Conventions (shown to the user for confirmation, ambiguity highlighted):
  * "GB 39" = the ball is on GB's 39. If GB has the ball that is own territory (yardline_100 = 61).
  * "up 3" / "down 7" / "tied" are relative to the team with the ball.
  * "TO 2-3" = timeouts (team with ball - other team).
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from gbtool.teams import normalize_team

DOWN_RE = re.compile(r"\b([1-4])(?:st|nd|rd|th)?(?:\s+down)?\s*(?:&|and)\s*(goal|inches|\d{1,2})\b", re.I)
QTR_RE = re.compile(r"\bq\s*([1-5])\b|\b([1-4])(?:st|nd|rd|th)\s+(?:quarter|qtr)\b|\b(ot|overtime)\b", re.I)
CLOCK_RE = re.compile(r"\b(\d{1,2}):(\d{2})\b")
UP_RE = re.compile(r"\b(?:up|leading|ahead|lead(?:ing)?)\s*(?:by\s*)?(\d{1,2})\b", re.I)
DOWNBY_RE = re.compile(r"\b(?:down|trail(?:ing)?|behind)\s*(?:by\s*)?(\d{1,2})\b", re.I)
TIED_RE = re.compile(r"\b(tied|tie)\b", re.I)
TO_RE = re.compile(r"\b(?:to|timeouts?)\s*(\d)\s*[-/]\s*(\d)\b", re.I)
SIDE_RE = re.compile(r"\b([a-z]{2,3})\s+(\d{1,2})\b", re.I)
OWN_RE = re.compile(r"\bown\s+(\d{1,2})\b", re.I)
OPP_RE = re.compile(r"\b(?:opp|opponent'?s?)\s+(\d{1,2})\b", re.I)
MID_RE = re.compile(r"\b(?:midfield|50)\b", re.I)


@dataclass
class ParsedState:
    fields: dict = field(default_factory=dict)
    ambiguous: list[str] = field(default_factory=list)
    missing: list[str] = field(default_factory=list)
    unparsed: str = ""

    def echo(self) -> str:
        return ", ".join(f"{k}={v}" for k, v in self.fields.items())


def _blank(text: str, span: tuple[int, int]) -> str:
    return text[: span[0]] + " " * (span[1] - span[0]) + text[span[1] :]


def parse_shorthand(text: str, posteam: str | None = None, defteam: str | None = None) -> ParsedState:
    res = ParsedState()
    f = res.fields
    t = text
    pos, dfn = (normalize_team(posteam) if posteam else None), (normalize_team(defteam) if defteam else None)

    m = DOWN_RE.search(t)
    if m:
        f["down"] = int(m.group(1))
        g = m.group(2).lower()
        if g == "goal":
            f["goal_to_go"] = True  # ydstogo = yardline_100, resolved once the yard line is known
        elif g == "inches":
            f["ydstogo"] = 1
        else:
            f["ydstogo"] = int(g)
        t = _blank(t, m.span())

    m = TO_RE.search(t)
    if m:
        f["posteam_timeouts_remaining"], f["defteam_timeouts_remaining"] = int(m.group(1)), int(m.group(2))
        t = _blank(t, m.span())

    m = QTR_RE.search(t)
    if m:
        f["qtr"] = 5 if m.group(3) else int(m.group(1) or m.group(2))
        t = _blank(t, m.span())

    m = CLOCK_RE.search(t)
    if m:
        mins, secs = int(m.group(1)), int(m.group(2))
        if secs >= 60:
            res.ambiguous.append(f"clock '{m.group(0)}' has seconds >= 60")
        elif mins > 15:
            res.ambiguous.append(f"clock '{m.group(0)}' exceeds a regulation quarter")
        f["clock_seconds_in_quarter"] = mins * 60 + secs
        t = _blank(t, m.span())

    if TIED_RE.search(t):
        f["score_differential"] = 0
        t = _blank(t, TIED_RE.search(t).span())
    else:
        m = UP_RE.search(t)
        if m:
            f["score_differential"] = int(m.group(1))
            t = _blank(t, m.span())
        else:
            m = DOWNBY_RE.search(t)
            if m:
                f["score_differential"] = -int(m.group(1))
                t = _blank(t, m.span())

    # yard line
    m = OWN_RE.search(t)
    if m:
        f["yardline_100"] = 100 - int(m.group(1))
        t = _blank(t, m.span())
    elif OPP_RE.search(t):
        m = OPP_RE.search(t)
        f["yardline_100"] = int(m.group(1))
        t = _blank(t, m.span())
    elif MID_RE.search(t):
        f["yardline_100"] = 50
        t = _blank(t, MID_RE.search(t).span())
    else:
        for m in SIDE_RE.finditer(t):
            try:
                abbr = normalize_team(m.group(1))
            except ValueError:
                continue
            yd = int(m.group(2))
            if not (1 <= yd <= 50):
                res.ambiguous.append(f"yard number {yd} must be 1-50 (use team abbreviation + number)")
                continue
            if pos is None:
                res.ambiguous.append(f"'{m.group(0)}': possession unknown, cannot convert to yardline_100")
                f["ball_on_side"], f["ball_on_yard"] = abbr, yd
            elif abbr == pos:
                f["yardline_100"] = 100 - yd
            elif abbr == dfn or dfn is None:
                f["yardline_100"] = yd
                if dfn is None:
                    res.ambiguous.append(f"'{m.group(0)}': assumed opponent side (defense team not given)")
            else:
                res.ambiguous.append(f"'{abbr}' is neither {pos} nor {dfn}")
            t = _blank(t, m.span())
            break

    if f.get("goal_to_go"):
        if "yardline_100" in f:
            f["ydstogo"] = f["yardline_100"]
            f.pop("goal_to_go")
        else:
            res.ambiguous.append("goal-to-go needs a yard line")

    for key, label in (
        ("down", "down & distance"),
        ("qtr", "quarter"),
        ("clock_seconds_in_quarter", "clock"),
        ("score_differential", "score"),
        ("yardline_100", "yard line"),
    ):
        if (
            key not in f
            and key != "yardline_100"
            or (key == "yardline_100" and key not in f and "ball_on_side" not in f)
        ):
            res.missing.append(label)

    if "qtr" in f and "clock_seconds_in_quarter" in f:
        q, s = f["qtr"], f["clock_seconds_in_quarter"]
        f["game_seconds_remaining"] = (4 - q) * 900 + s if q <= 4 else s
        f["half_seconds_remaining"] = (s + 900 if q == 1 else s) if q <= 4 else s

    res.unparsed = re.sub(r"[\s,;]+", " ", t).strip()
    if res.unparsed:
        res.ambiguous.append(f"could not parse: '{res.unparsed}'")
    return res
