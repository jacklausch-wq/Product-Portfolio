# Video Translator

**Offline English video subtitler for macOS — 11 target languages.**
Drop in a video with English speech, pick a language, and get the same video back with subtitles in
that language. Transcription, translation and rendering all run on your Mac. Nothing is uploaded anywhere.

## Languages

| Language | Output suffix | OPUS-MT option | UI theme (flag) |
|---|---|---|---|
| Ukrainian (default) | `.uk` | yes | Ukraine |
| Latvian | `.lv` | yes | Latvia |
| Estonian | `.et` | yes | Estonia |
| Lithuanian | `.lt` | yes | Lithuania |
| Japanese | `.ja` | no (NLLB only) | Japan |
| German | `.de` | yes | Germany |
| Spanish (Latin America) | `.es-419` | yes | Mexico |
| Spanish (Spain) | `.es-ES` | yes | Spain |
| French | `.fr` | yes | France |
| Italian | `.it` | yes | Italy |
| Tagalog | `.tl` | yes | Philippines |

Picking a language re-themes the whole window in that nation's flag colours and shows the flag
(rendered from the official-proportion SVGs in `assets/flags/`). One NLLB-200 download covers every
language. The translation models have a single Spanish, so the two Spanish options produce the same
text; they differ in flag, label and file suffix. Japanese subtitles are rendered in Hiragino Sans
and line-broken by character width.

## How it stays private

| Step | What runs | Network? |
|---|---|---|
| Speech → English text | [faster-whisper](https://github.com/SYSTRAN/faster-whisper) (Whisper, CTranslate2, CPU) | No |
| English → target language | Meta NLLB-200 or OPUS-MT via `transformers` (Apple GPU / CPU) | No |
| Subtitles into video | ffmpeg + libass (VideoToolbox hardware encode) | No |
| One-time model download | `python -m video_translator.models download …` in a separate process | Yes, model weights only, from huggingface.co |

- The app process starts with `HF_HUB_OFFLINE=1` and loads every model with `local_files_only=True`, so it cannot reach the network even by accident.
- Downloads happen only when you click **Download missing models** and confirm the dialog. They fetch model files only; your video, audio and text never leave the machine.
- After the models are downloaded you can turn Wi-Fi off and the app keeps working.
- Models are cached in `~/.cache/huggingface/hub` (shared with other Hugging Face tools).

## Install — one step (downloads everything it needs)

Open **Terminal** (⌘-Space, type "Terminal") and paste:

```bash
zsh -c "$(curl -fsSL https://raw.githubusercontent.com/jacklausch-wq/Product-Portfolio/main/Video%20Translator/install.sh)"
```

That single command downloads the app into `~/Applications/Video Translator` and then installs
everything else, asking before each big step:

| What | Why | Size | Installed by |
|---|---|---|---|
| [Homebrew](https://brew.sh) | package manager for the next two (skipped if present; asks for your Mac password) | ~0.5 GB | official Homebrew installer |
| Python 3.10+ | runs the app | ~0.1 GB | `brew install python` |
| ffmpeg (with libass) | reads video, renders subtitles | ~0.2 GB | `brew install ffmpeg` |
| Python packages (PySide6, PyTorch, transformers, faster-whisper…) | UI + AI runtime, in a private `.venv` | ~1.5 GB | `pip` |
| Distil-Whisper Large v3 | English speech recognition | 1.5 GB | from huggingface.co, one time |
| NLLB-200 600M | translation into all 11 languages | 2.5 GB | from huggingface.co, one time |

When it finishes, the app opens. From then on, double-click **Video Translator.app** in
`~/Applications/Video Translator` (keep it inside that folder) or run `./run.sh` there.
Re-running the command updates the app and keeps the packages and models already installed.

No Ollama, API keys or accounts are needed: every model runs inside the app itself, offline.

**Requirements:** macOS 12+ on Apple Silicon (Intel works, slower), ~6 GB free disk, internet for
the one-time install.

### Install manually instead

1. Download this repository (**Code → Download ZIP**) and copy the `Video Translator` folder
   somewhere permanent, e.g. `~/Applications`.
2. In Terminal: `cd ~/Applications/"Video Translator" && ./setup.sh`
   (same steps as above; `./setup.sh --yes` answers yes to everything except Homebrew).

Using Claude Code instead? Open the `Video Translator` folder as a workspace and say "set this up and run it".
The included `CLAUDE.md` tells Claude exactly what to do.

## Use

1. Drop a video (MP4, MOV, MKV, WebM, AVI …).
2. Pick the **subtitle language**.
3. Download the two models once (recommended: Distil-Whisper Large v3 + NLLB-200 600M, ~4 GB).
4. Pick **Rendered into the picture** (works in any player) or **Separate track** (switchable, no re-encode).
5. Click **Create … subtitles**.

Outputs land next to the video (or in the folder you chose):

- `name.<lang>.mp4` — subtitled video (e.g. `name.lv.mp4`)
- `name.<lang>.srt` — translated subtitles (editable; re-usable in any editor)
- `name.en.srt` — English transcript with the same timing

### Command line

```bash
.venv/bin/python -m video_translator.cli video.mp4 --lang lv --whisper distil-large-v3 --translator nllb-600m --mode burn --size medium
.venv/bin/python -m video_translator.models status
```

## Model choices

| Speech model | Size | Notes |
|---|---|---|
| distil-large-v3 (default) | 1.5 GB | Near large-v3 accuracy for English, several times faster |
| small.en | 0.5 GB | Fastest; more mistakes on names and noisy audio |
| medium.en | 1.5 GB | Solid middle ground |
| large-v3 | 3.1 GB | Most accurate, slowest |

| Translation model | Size | Notes |
|---|---|---|
| NLLB-200 600M (default) | 2.5 GB | One model for all 11 languages, good fluency |
| NLLB-200 1.3B | 5.5 GB | Better still; needs more RAM and time |
| OPUS-MT en→(language) | 0.3–0.5 GB each | Small and quick; adequate; not offered for Japanese |

Rough speed on an M-series Mac with the defaults: about 1× real time for transcription and translation, plus the video re-encode (hardware accelerated).

## How subtitles are built

Whisper gives word-level timestamps. Words are grouped into sentences (punctuation, pauses), each sentence is translated as a whole so the target grammar stays coherent, then long sentences are split into cues of at most ~6 s / 2 lines, breaking at clause punctuation where possible. Cues get a short lead-out and never overlap.

## Layout

```
video_translator/
  app.py         PySide6 desktop UI (flag-colour themes)
  languages.py   target languages: codes, fonts, flag colours
  pipeline.py    orchestration (probe → audio → transcribe → translate → cues → render)
  transcribe.py  faster-whisper wrapper
  translate.py   NLLB / OPUS-MT wrapper
  subtitles.py   sentence + cue building, SRT / ASS writers
  media.py       ffmpeg / ffprobe helpers
  models.py      model registry, cache checks, download subprocess
  cli.py         command-line entry point
tests/
  make_test_video.sh   builds a spoken-English sample with macOS `say`
  test_subtitles.py    unit tests for cue logic (incl. Japanese) and language registry
assets/flags/    national flag SVGs (Wikimedia Commons, public domain)
```

Run tests: `.venv/bin/python tests/test_subtitles.py`

## Sharing with teammates

```bash
./build_release.sh      # → dist/Video Translator-<version>.zip (~10 MB: source, launcher, sample video)
```

Post the zip in Slack. It deliberately contains no `.venv` and no models; each teammate's `setup.sh`
run rebuilds those locally, so nothing large or machine-specific is shared.
