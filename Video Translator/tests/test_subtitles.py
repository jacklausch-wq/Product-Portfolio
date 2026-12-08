"""Quick checks for the cue-building logic. Run: .venv/bin/python -m pytest tests  (or python tests/test_subtitles.py)"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from video_translator.subtitles import (MAX_CUE_CHARS, MAX_CUE_SECONDS, Word, build_sentences, sentence_to_cues,
                               sentences_to_cues, text_width, wrap_lines, write_srt, write_ass)


def words_from(text, start=0.0, per_word=0.4):
    out, t = [], start
    for w in text.split():
        out.append(Word(w, t, t + per_word))
        t += per_word + 0.05
    return out


def test_sentence_split_on_punctuation_and_gaps():
    ws = words_from("Hello there. How are you today?")
    ws += [Word("Fine", 20.0, 20.4), Word("thanks", 20.5, 20.9)]  # long gap -> new sentence
    sents = build_sentences(ws)
    assert [s.text for s in sents] == ["Hello there.", "How are you today?", "Fine thanks"]


def test_long_sentence_is_split_into_multiple_cues():
    text = " ".join(["word"] * 40)  # 40 words * 0.45s = 18s
    s = build_sentences(words_from(text))[0]
    s.translation = " ".join(["слово"] * 40)
    cues = sentence_to_cues(s)
    assert len(cues) >= 3
    for c in cues:
        assert c.duration <= MAX_CUE_SECONDS + 0.5
        assert all(len(line) <= 60 for line in c.text.split("\n"))
    assert " ".join(" ".join(c.text.split()) for c in cues) == s.translation


def test_cues_never_overlap_and_have_min_duration():
    ws = words_from("One. Two. Three. Four.", per_word=0.2)
    sents = build_sentences(ws)
    for s in sents:
        s.translation = s.text
    cues = sentences_to_cues(sents, media_duration=30)
    for a, b in zip(cues, cues[1:]):
        assert a.end <= b.start
    for c in cues:
        assert c.duration >= 0.2 - 1e-6


def test_wrap_balances_two_lines():
    t = "Дякую, що приєдналися до сьогоднішнього брифінгу, друзі"
    w = wrap_lines(t)
    lines = w.split("\n")
    assert len(lines) == 2 and all(len(l) <= 42 for l in lines)


def test_writers(tmp_path=Path("/tmp")):
    sents = build_sentences(words_from("Hello world. Goodbye world."))
    for s in sents:
        s.translation = "Привіт, світе." if s.text.startswith("Hello") else "Прощавай, світе."
    cues = sentences_to_cues(sents)
    srt = tmp_path / "t.srt"; ass = tmp_path / "t.ass"
    write_srt(cues, srt); write_ass(cues, ass, 1920, 1080)
    assert "Привіт, світе." in srt.read_text() and "-->" in srt.read_text()
    a = ass.read_text()
    assert "PlayResX: 1920" in a and "Dialogue:" in a and "Прощавай" in a


def test_japanese_without_spaces_splits_into_cues():
    text = " ".join(["word"] * 40)
    s = build_sentences(words_from(text))[0]
    s.translation = "本日はブリーフィングにご参加いただきありがとうございます。" * 4
    cues = sentence_to_cues(s)
    assert len(cues) >= 3, cues
    joined = "".join(c.text.replace("\n", "") for c in cues)
    assert joined == s.translation                     # nothing lost, no spaces inserted
    for c in cues:
        assert all(text_width(line) <= 60 for line in c.text.split("\n"))
        assert not c.text.startswith(("。", "、"))      # never start a cue with closing punctuation


def test_japanese_wrap_uses_display_width():
    w = wrap_lines("本日はブリーフィングにご参加いただきありがとうございます。")  # 29 chars = 58 columns
    assert len(w.split("\n")) == 2 and " " not in w


def test_every_language_has_a_flag_and_valid_settings():
    from video_translator.languages import LANGUAGES
    from video_translator.models import resolve_translator, translators_for
    root = Path(__file__).resolve().parent.parent
    assert len({l.key for l in LANGUAGES}) == len(LANGUAGES) == 11
    for l in LANGUAGES:
        assert (root / "assets" / "flags" / l.flag_file).exists(), l.flag_file
        assert resolve_translator("nllb-600m", l).kind == "nllb"
        assert translators_for(l)[0].key == "nllb-600m"
        if l.opus_repo:
            assert resolve_translator("opus-mt", l).repo == l.opus_repo


if __name__ == "__main__":
    import inspect
    fns = [f for n, f in globals().items() if n.startswith("test_") and inspect.isfunction(f)]
    for f in fns:
        f(); print("ok", f.__name__)
