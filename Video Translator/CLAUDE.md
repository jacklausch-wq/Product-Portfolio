# Video Translator — instructions for Claude Code

This folder is a complete, working macOS desktop app: it takes a video with English speech and
produces the same video with subtitles in a chosen language (Ukrainian, Latvian, Estonian,
Lithuanian, Japanese, German, Spanish LATAM/Spain, French, Italian, Tagalog). **Everything runs locally.** If a user drops this
folder into a workspace and asks you to "set it up", "install it", "run it" or "make it work",
do the following and nothing more.

## Setup (what the user wants)

1. Run the installer from this folder. It is idempotent and safe to re-run:
   ```bash
   ./setup.sh --yes --no-launch
   ```
   It strips the macOS quarantine flag, checks Homebrew / Python 3.10+ / ffmpeg (installing Python
   and ffmpeg via `brew` if missing), creates `.venv`, installs packages, and downloads the two
   recommended models (~4 GB, one time, from huggingface.co). If Homebrew itself is missing, tell
   the user to install it from https://brew.sh and stop; do not pipe curl into bash on their behalf.
2. Verify:
   ```bash
   .venv/bin/python -m video_translator.models status
   .venv/bin/python tests/test_subtitles.py
   ```
3. Launch the app for the user:
   ```bash
   open "Video Translator.app"
   ```
   (or `./run.sh`). Optional smoke test on the bundled sample, takes ~30 s:
   ```bash
   .venv/bin/python -m video_translator.cli tests/sample_en.mp4 --out /tmp/video-translator-test
   ```

## Hard constraints — do not change these

- **No cloud services.** Transcription (faster-whisper), translation (NLLB-200 / OPUS-MT via
  transformers) and rendering (ffmpeg) must stay local. Never add OpenAI/Google/DeepL/any API call.
- The app process runs with `HF_HUB_OFFLINE=1` and loads models with `local_files_only=True`.
  The only network access is `python -m video_translator.models download …`, run as a subprocess after the
  user confirms. Keep that separation.
- Do not pip install anything outside `.venv`. Do not modify system settings.

## Layout

- `video_translator/app.py` PySide6 UI · `languages.py` target languages + flag themes · `pipeline.py` orchestration · `transcribe.py` · `translate.py`
  · `subtitles.py` (sentence/cue logic, SRT/ASS) · `media.py` (ffmpeg) · `models.py` · `cli.py`
- `Video Translator.app` is a thin launcher that runs `.venv/bin/python -m video_translator.app` from this folder.
  It must stay next to the `video_translator/` package and `.venv`; do not move it elsewhere.
- Tested on Apple Silicon (macOS 26, Python 3.14, ffmpeg 8). Intel Macs use `requirements-intel.txt`
  (untested).

## Common problems

- "ffmpeg not found": `brew install ffmpeg` (needs libass, which the Homebrew build includes).
- Gatekeeper blocks `Video Translator.app`: run `xattr -dr com.apple.quarantine .` in this folder
  (setup.sh already does this).
- Python 3.9 (`/usr/bin/python3`) is too old; use Homebrew Python.
- Model download fails: check internet, re-run `.venv/bin/python -m video_translator.models download distil-large-v3 nllb-600m`.
