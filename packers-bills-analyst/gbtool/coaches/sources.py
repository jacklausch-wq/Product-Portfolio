"""Staff source check (network step, spec 7.9). Best-effort Wikipedia team-season check: every registry
name must appear on the page. Anything missing or an unparseable page -> NEEDS_REVIEW with a diff.
The coding agent may propose fixes; only the user confirms. TODO: parse the staff table by role."""

from __future__ import annotations

import re
import urllib.request

from gbtool.coaches.gate import Status, _norm
from gbtool.teams import TEAM_NAMES


def wikipedia_url(team: str, season: int) -> str:
    return f"https://en.wikipedia.org/wiki/{season}_{TEAM_NAMES[team].replace(' ', '_')}_season"


def fetch_page_text(url: str, timeout: int = 20) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": "gbtool-staff-check/0.1 (non-commercial)"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        html = r.read().decode("utf-8", errors="replace")
    return re.sub(r"<[^>]+>", " ", html)


def compare(roles: dict, page_text: str) -> list[dict]:
    text = _norm(page_text)
    diff = []
    for role, person in roles.items():
        if not person:
            diff.append({"role": role, "registry": None, "found_on_page": False, "note": "missing in registry"})
        else:
            diff.append({"role": role, "registry": person, "found_on_page": _norm(person) in text, "note": ""})
    return diff


def check_team(team: str, season: int, roles: dict, fetch=fetch_page_text) -> dict:
    url = wikipedia_url(team, season)
    try:
        text = fetch(url)
    except Exception as e:
        return {"team": team, "source_url": url, "status": Status.NEEDS_REVIEW.value, "error": repr(e), "diff": []}
    if len(text) < 2000:
        return {
            "team": team,
            "source_url": url,
            "status": Status.NEEDS_REVIEW.value,
            "error": "unparseable or empty page",
            "diff": [],
        }
    diff = compare(roles, text)
    bad = [d for d in diff if not d["found_on_page"]]
    return {
        "team": team,
        "source_url": url,
        "status": (Status.NEEDS_REVIEW if bad else Status.VERIFIED).value,
        "diff": diff,
    }
