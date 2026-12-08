"""Command-line runner: python -m video_translator.cli VIDEO [options]"""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

os.environ.setdefault("HF_HUB_OFFLINE", "1")
os.environ.setdefault("TRANSFORMERS_OFFLINE", "1")
os.environ.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")
os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")

from . import languages, pipeline  # noqa: E402
from .models import ALL_MODELS, TRANSLATION_MODELS, WHISPER_MODELS, resolve_translator  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser(description="Offline English video subtitler (translates into a chosen language)")
    ap.add_argument("video", type=Path)
    ap.add_argument("--lang", default=languages.DEFAULT.key, choices=[l.key for l in languages.LANGUAGES],
                    help="target language (default: uk)")
    ap.add_argument("--whisper", default=WHISPER_MODELS[0].key, choices=[m.key for m in WHISPER_MODELS])
    ap.add_argument("--translator", default=TRANSLATION_MODELS[0].key, choices=[m.key for m in TRANSLATION_MODELS],
                    help="opus-mt picks the small dedicated model for --lang (not available for ja)")
    ap.add_argument("--mode", default="burn", choices=["burn", "soft"])
    ap.add_argument("--size", default="medium", choices=["small", "medium", "large"])
    ap.add_argument("--font", default=None, help="subtitle font (default depends on the language)")
    ap.add_argument("--out", type=Path, default=None, help="output folder (default: next to the video)")
    a = ap.parse_args()

    lang = languages.get(a.lang)
    try:
        translator = resolve_translator(a.translator, lang)
    except ValueError as e:
        ap.error(str(e))
    opts = pipeline.Options(video=a.video.resolve(), out_dir=(a.out or a.video.parent).resolve(),
                            whisper=ALL_MODELS[a.whisper], translator=translator, language=lang,
                            mode=a.mode, size=a.size, font=a.font)
    last = [""]

    def on_progress(stage, frac, msg):
        line = f"[{frac*100:5.1f}%] {msg}"
        if msg and line != last[0]:
            print(line, flush=True)
            last[0] = line

    try:
        r = pipeline.run(opts, on_progress, lambda m: print("   " + m, flush=True))
    except pipeline.Cancelled:
        print("Cancelled")
        return 130
    print(f"\nVideo:      {r.video_out}\nSubtitles:  {r.srt_target}\n"
          f"{r.n_sentences} sentences → {r.n_cues} cues in {r.seconds:.0f}s")
    return 0


if __name__ == "__main__":
    sys.exit(main())
