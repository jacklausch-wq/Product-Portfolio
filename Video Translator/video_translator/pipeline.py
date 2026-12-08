"""End-to-end: video → audio → English words → sentences → target language → cues → subtitled video."""
from __future__ import annotations

import shutil
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from . import languages, media
from .languages import Language
from .media import Cancelled, MediaInfo
from .models import ModelSpec, is_cached
from .subtitles import build_sentences, sentences_to_cues, write_ass, write_srt
from .transcribe import transcribe
from .translate import Translator

ProgressFn = Callable[[str, float, str], None]  # (stage, overall_fraction, message)
LogFn = Callable[[str], None]
CancelFn = Callable[[], bool]


@dataclass
class Options:
    video: Path
    out_dir: Path
    whisper: ModelSpec
    translator: ModelSpec
    mode: str = "burn"        # "burn" | "soft"
    size: str = "medium"      # "small" | "medium" | "large"
    language: Language = languages.DEFAULT
    font: str | None = None   # None = the language's default subtitle font
    keep_english_srt: bool = True


@dataclass
class Result:
    video_out: Path
    srt_target: Path
    srt_en: Path | None
    n_sentences: int
    n_cues: int
    seconds: float


def _unique(path: Path) -> Path:
    if not path.exists():
        return path
    for i in range(2, 1000):
        cand = path.with_name(f"{path.stem} ({i}){path.suffix}")
        if not cand.exists():
            return cand
    return path


def _noop(*_a, **_k):
    pass


def run(opts: Options, on_progress: ProgressFn = _noop, log: LogFn = _noop,
        is_cancelled: CancelFn = lambda: False) -> Result:
    t0 = time.time()
    if not is_cached(opts.whisper):
        raise RuntimeError(f"Speech model '{opts.whisper.label}' is not downloaded yet.")
    if not is_cached(opts.translator):
        raise RuntimeError(f"Translation model '{opts.translator.label}' is not downloaded yet.")

    # stage boundaries as fractions of the overall bar
    stages = {"probe": (0.00, 0.02), "audio": (0.02, 0.05), "transcribe": (0.05, 0.45),
              "translate": (0.45, 0.68), "render": (0.68, 1.00)}

    last_msg = [""]

    def prog(stage: str, frac: float, msg: str = ""):
        lo, hi = stages[stage]
        if msg:
            last_msg[0] = msg
        on_progress(stage, lo + (hi - lo) * max(0.0, min(1.0, frac)), last_msg[0])

    tmp = Path(tempfile.mkdtemp(prefix="video-translator-"))
    try:
        prog("probe", 0, "Reading video…")
        info: MediaInfo = media.probe(opts.video)
        log(f"{info.width}x{info.height} {info.video_codec}, {info.duration:.1f}s, "
            f"audio: {info.audio_codec or 'none'}")
        if not info.has_audio:
            raise RuntimeError("This video has no audio track, so there is nothing to transcribe.")
        prog("probe", 1)

        prog("audio", 0, "Extracting audio…")
        wav = tmp / "audio.wav"
        media.extract_audio(opts.video, wav)
        prog("audio", 1)

        prog("transcribe", 0, "Transcribing English speech (on this Mac)…")
        words = transcribe(wav, opts.whisper, info.duration,
                           lambda f: prog("transcribe", f, "Transcribing English speech (on this Mac)…"),
                           is_cancelled, log)
        if not words:
            raise RuntimeError("No speech was detected in this video.")
        sentences = build_sentences(words)
        log(f"Grouped into {len(sentences)} sentences.")
        prog("transcribe", 1)

        lang = opts.language
        tmsg = f"Translating to {lang.name} (on this Mac)…"
        prog("translate", 0, tmsg)
        tr = Translator(opts.translator, lang, log)
        try:
            translations = tr.translate([s.text for s in sentences],
                                        lambda f: prog("translate", f, tmsg),
                                        is_cancelled)
        finally:
            tr.close()
        for s, t in zip(sentences, translations):
            s.translation = t
        prog("translate", 1)

        cues_tr = sentences_to_cues(sentences, use_translation=True, media_duration=info.duration)
        cues_en = sentences_to_cues(sentences, use_translation=False, media_duration=info.duration)
        opts.out_dir.mkdir(parents=True, exist_ok=True)
        stem = opts.video.stem
        srt_tr = _unique(opts.out_dir / f"{stem}.{lang.key}.srt")
        write_srt(cues_tr, srt_tr)
        srt_en = None
        if opts.keep_english_srt:
            srt_en = _unique(opts.out_dir / f"{stem}.en.srt")
            write_srt(cues_en, srt_en)
        log(f"Wrote {srt_tr.name}" + (f" and {srt_en.name}" if srt_en else ""))

        video_out = _unique(opts.out_dir / f"{stem}.{lang.key}.mp4")
        if opts.mode == "soft":
            smsg = f"Adding {lang.name} subtitle track…"
            prog("render", 0, smsg)
            media.mux_soft_subtitles(info, srt_tr, video_out,
                                     lambda f: prog("render", f, smsg),
                                     is_cancelled, log, lang.iso639_2, lang.native)
        else:
            prog("render", 0, "Rendering subtitles into the video…")
            ass = tmp / "subs.ass"
            write_ass(cues_tr, ass, info.width, info.height, size=opts.size, font=opts.font or lang.font)
            media.burn_subtitles(info, ass, video_out,
                                 lambda f: prog("render", f, "Rendering subtitles into the video…"),
                                 is_cancelled, log)
        prog("render", 1, "Done")
        return Result(video_out, srt_tr, srt_en, len(sentences), len(cues_tr), time.time() - t0)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
