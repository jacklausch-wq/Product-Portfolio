"""Local speech-to-text with faster-whisper (CTranslate2). CPU, int8, no network."""
from __future__ import annotations

import os
from pathlib import Path
from typing import Callable

from .media import Cancelled
from .models import ModelSpec, local_path
from .subtitles import Word


def transcribe(audio_path: Path, spec: ModelSpec, duration: float,
               progress: Callable[[float], None],
               is_cancelled: Callable[[], bool],
               log: Callable[[str], None]) -> list[Word]:
    from faster_whisper import WhisperModel

    threads = max(1, (os.cpu_count() or 4) - 1)
    log(f"Loading speech model ({spec.key})…")
    model = WhisperModel(str(local_path(spec)), device="cpu", compute_type="int8",
                         cpu_threads=threads, local_files_only=True)
    try:
        segments, info = model.transcribe(
            str(audio_path),
            language="en",
            beam_size=5,
            vad_filter=True,
            vad_parameters={"min_silence_duration_ms": 500, "speech_pad_ms": 300},
            word_timestamps=True,
            condition_on_previous_text=False,
        )
        total = duration or info.duration or 1.0
        words: list[Word] = []
        n_seg = 0
        for seg in segments:
            if is_cancelled():
                raise Cancelled()
            n_seg += 1
            if seg.words:
                for w in seg.words:
                    t = w.word.strip()
                    if t:
                        words.append(Word(t, float(w.start), float(w.end)))
            elif seg.text.strip():
                # no word timings for this segment; spread its words evenly
                toks = seg.text.split()
                step = (seg.end - seg.start) / max(len(toks), 1)
                for i, t in enumerate(toks):
                    words.append(Word(t, seg.start + i * step, seg.start + (i + 1) * step))
            progress(min(1.0, seg.end / total))
        log(f"Transcribed {n_seg} segments, {len(words)} words.")
        return words
    finally:
        del model
