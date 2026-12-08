"""Turn timed words into sentences, then into well-formed subtitle cues; write SRT / ASS."""
from __future__ import annotations

import math
import re
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable

MAX_CUE_SECONDS = 6.0     # longest a single cue stays on screen
MAX_CUE_CHARS = 84        # ~2 lines of 42
MAX_LINE_CHARS = 42
MIN_CUE_SECONDS = 1.0
CUE_GAP = 0.05            # minimum gap between consecutive cues
LEAD_OUT = 0.25           # keep a cue up slightly after the last word

_SENT_END = re.compile(r"[.!?…。！？]+[\"'”’)\]」』）]*\s*$")
_CLAUSE_END = re.compile(r"[,;:—–\-、，；：]+[\"'”’)\]」』）]*\s*$")

# Scripts written without spaces between words (Japanese, Chinese). Text in these is
# tokenised per character, keeping closing punctuation attached so a line never starts with it.
_CJK_CHAR = re.compile(r"[\u3040-\u30ff\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff\uff66-\uff9f]")
_CJK_TOKEN = re.compile(r"(?:[A-Za-z0-9'’.\-]+|\S)[。、，．！？」』）〕】…ー・)\]]*\s*")


def _is_cjk(text: str) -> bool:
    return len(_CJK_CHAR.findall(text)) >= max(1, len(text) * 0.25)


def _tokens(text: str) -> tuple[list[str], str]:
    """Split text into breakable tokens; returns (tokens, joiner)."""
    if _is_cjk(text):
        return _CJK_TOKEN.findall(" ".join(text.split())), ""
    return text.split(), " "


def _join(toks: list[str], joiner: str) -> str:
    return joiner.join(toks).strip()


def text_width(text: str) -> int:
    """Display width in 'half-width' columns: CJK characters count double."""
    return sum(2 if unicodedata.east_asian_width(c) in "WF" else 1 for c in text)


@dataclass
class Word:
    text: str
    start: float
    end: float


@dataclass
class Sentence:
    words: list[Word]
    translation: str = ""

    @property
    def text(self) -> str:
        return " ".join(w.text for w in self.words)

    @property
    def start(self) -> float:
        return self.words[0].start

    @property
    def end(self) -> float:
        return self.words[-1].end


@dataclass
class Cue:
    start: float
    end: float
    text: str  # may contain "\n" line breaks

    @property
    def duration(self) -> float:
        return self.end - self.start


# ---------------------------------------------------------------- sentences

def build_sentences(words: Iterable[Word], max_gap: float = 1.2,
                    soft_max_words: int = 28, hard_max_words: int = 45) -> list[Sentence]:
    words = [w for w in words if w.text.strip()]
    sentences: list[Sentence] = []
    cur: list[Word] = []
    for i, w in enumerate(words):
        cur.append(w)
        nxt = words[i + 1] if i + 1 < len(words) else None
        text = w.text.strip()
        end = False
        if nxt is None:
            end = True
        elif _SENT_END.search(text):
            end = True
        elif nxt.start - w.end > max_gap:
            end = True
        elif len(cur) >= soft_max_words and _CLAUSE_END.search(text):
            end = True
        elif len(cur) >= hard_max_words:
            end = True
        if end:
            sentences.append(Sentence(words=cur))
            cur = []
    return sentences


# ---------------------------------------------------------------- cues

def _split_words_by_time(words: list[Word], k: int) -> list[list[Word]]:
    """Split words into k contiguous groups at word boundaries near equal time targets,
    preferring boundaries that fall after clause punctuation."""
    if k <= 1 or len(words) <= 1:
        return [words]
    k = min(k, len(words))
    start, end = words[0].start, words[-1].end
    total = max(end - start, 1e-6)
    boundaries: list[int] = []  # index j means split after words[j]
    prev = -1
    for i in range(1, k):
        target = start + total * i / k
        best_j, best_score = None, float("inf")
        # must leave room for the remaining groups
        lo = prev + 1
        hi = len(words) - (k - i) - 1
        for j in range(lo, hi + 1):
            dist = abs(words[j].end - target)
            if _CLAUSE_END.search(words[j].text) or _SENT_END.search(words[j].text):
                dist -= 0.8
            if j + 1 < len(words):
                gap = words[j + 1].start - words[j].end
                dist -= min(gap, 0.6)
            if dist < best_score:
                best_score, best_j = dist, j
        if best_j is None:
            break
        boundaries.append(best_j)
        prev = best_j
    groups, last = [], 0
    for b in boundaries:
        groups.append(words[last:b + 1])
        last = b + 1
    groups.append(words[last:])
    return [g for g in groups if g]


def _split_text_proportional(text: str, weights: list[int]) -> list[str]:
    """Split translated text into len(weights) parts, roughly proportional to weights,
    preferring to break after punctuation."""
    toks, joiner = _tokens(text)
    n = len(toks)
    k = len(weights)
    window = 3 if joiner else max(3, n // 8)
    if k <= 1 or n <= 1:
        return [text] + [""] * (k - 1)
    total = sum(weights) or 1
    parts, last = [], 0
    cum = 0
    for i in range(k - 1):
        cum += weights[i]
        target = round(n * cum / total)
        lo = max(last + 1, target - window)
        hi = min(n - (k - 1 - i), target + window)
        best, best_score = None, float("inf")
        for j in range(lo, hi + 1):
            score = abs(j - target)
            if j - 1 >= 0 and (_CLAUSE_END.search(toks[j - 1]) or _SENT_END.search(toks[j - 1])):
                score -= 2.5 if joiner else window * 0.6
            if score < best_score:
                best_score, best = score, j
        if best is None or best <= last:
            best = min(max(last + 1, target), n - (k - 1 - i))
        parts.append(_join(toks[last:best], joiner))
        last = best
    parts.append(_join(toks[last:], joiner))
    return parts


def wrap_lines(text: str, max_line: int = MAX_LINE_CHARS) -> str:
    toks, joiner = _tokens(text)
    text = _join(toks, joiner)
    width = text_width(text)
    if width <= max_line:
        return text
    n_lines = max(2, math.ceil(width / max_line))
    target = width / n_lines
    lines, cur = [], []
    cur_len = 0
    for i, t in enumerate(toks):
        w = text_width(t.strip()) if not joiner else len(t)
        add = w + (1 if cur and joiner else 0)
        remaining_lines = n_lines - len(lines)
        if cur and cur_len + add > target * 1.08 and remaining_lines > 1:
            lines.append(_join(cur, joiner))
            cur, cur_len = [t], w
        else:
            cur.append(t)
            cur_len += add
    if cur:
        lines.append(_join(cur, joiner))
    # If a line is still too long and we have budget, no further action — libass will
    # soft-wrap as a last resort.
    return "\n".join(lines)


def sentence_to_cues(sent: Sentence, text: str | None = None) -> list[Cue]:
    text = (text if text is not None else sent.translation) or sent.text
    toks, joiner = _tokens(text)
    text = _join(toks, joiner)
    if not text:
        return []
    dur = max(sent.end - sent.start, 0.01)
    k = max(1, math.ceil(dur / MAX_CUE_SECONDS), math.ceil(text_width(text) / MAX_CUE_CHARS))
    k = min(k, len(sent.words), max(1, len(toks)))
    if k == 1:
        return [Cue(sent.start, sent.end, wrap_lines(text))]
    groups = _split_words_by_time(sent.words, k)
    parts = _split_text_proportional(text, [len(g) for g in groups])
    cues = []
    for g, p in zip(groups, parts):
        if p.strip():
            cues.append(Cue(g[0].start, g[-1].end, wrap_lines(p)))
    return cues


def polish_cues(cues: list[Cue], media_duration: float | None = None) -> list[Cue]:
    cues = sorted((c for c in cues if c.text.strip()), key=lambda c: c.start)
    for i, c in enumerate(cues):
        nxt = cues[i + 1] if i + 1 < len(cues) else None
        nxt_start = nxt.start if nxt else (media_duration or c.end + 10)
        # give the reader a little time after the last word, and a minimum on-screen time,
        # but never run into the next cue
        desired = max(c.end + LEAD_OUT, c.start + MIN_CUE_SECONDS)
        end = min(desired, nxt_start - CUE_GAP)
        if end <= c.start + 0.2:  # cramped: keep the original end, clamp to the next cue
            end = min(max(c.end, c.start + 0.2), nxt_start)
        c.end = max(end, c.start + 0.05)
        if nxt and nxt.start < c.end:
            nxt.start = c.end
    return cues


def sentences_to_cues(sentences: list[Sentence], use_translation: bool = True,
                      media_duration: float | None = None) -> list[Cue]:
    cues: list[Cue] = []
    for s in sentences:
        cues.extend(sentence_to_cues(s, s.translation if use_translation else s.text))
    return polish_cues(cues, media_duration)


# ---------------------------------------------------------------- writers

def _srt_time(t: float) -> str:
    t = max(0.0, t)
    h = int(t // 3600)
    m = int((t % 3600) // 60)
    s = int(t % 60)
    ms = int(round((t - int(t)) * 1000))
    if ms == 1000:
        s, ms = s + 1, 0
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def write_srt(cues: list[Cue], path: Path) -> None:
    lines = []
    for i, c in enumerate(cues, 1):
        lines.append(f"{i}\n{_srt_time(c.start)} --> {_srt_time(c.end)}\n{c.text}\n")
    path.write_text("\n".join(lines), encoding="utf-8")


def _ass_time(t: float) -> str:
    t = max(0.0, t)
    h = int(t // 3600)
    m = int((t % 3600) // 60)
    s = t % 60
    return f"{h:d}:{m:02d}:{s:05.2f}"


SIZE_FACTORS = {"small": 0.80, "medium": 1.0, "large": 1.25}


def write_ass(cues: list[Cue], path: Path, width: int, height: int,
              size: str = "medium", font: str = "Helvetica Neue") -> None:
    base = height * 0.048
    fs = max(14, round(base * SIZE_FACTORS.get(size, 1.0)))
    outline = max(1.5, round(fs * 0.055, 1))
    shadow = max(0.5, round(fs * 0.03, 1))
    margin_v = round(height * 0.045)
    margin_h = round(width * 0.06)
    header = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {width}
PlayResY: {height}
WrapStyle: 0
ScaledBorderAndShadow: yes
YCbCr Matrix: TV.709

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,{font},{fs},&H00FFFFFF,&H000000FF,&H00101010,&H96000000,-1,0,0,0,100,100,0,0,1,{outline},{shadow},2,{margin_h},{margin_h},{margin_v},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    events = []
    for c in cues:
        text = c.text.replace("{", "(").replace("}", ")").replace("\n", "\\N")
        events.append(f"Dialogue: 0,{_ass_time(c.start)},{_ass_time(c.end)},Default,,0,0,0,,{text}")
    path.write_text(header + "\n".join(events) + "\n", encoding="utf-8")
