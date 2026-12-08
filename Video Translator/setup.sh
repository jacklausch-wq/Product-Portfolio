#!/bin/zsh
# Video Translator installer / first-run setup. Safe to run again at any time.
#
#   cd ~/Downloads/"Video Translator" && ./setup.sh
#
# What it does (all on this Mac):
#   1. removes the macOS "downloaded from the internet" quarantine flag from this folder
#   2. checks for Homebrew, Python 3.10+ and ffmpeg (offers to install any that are missing)
#   3. creates a private .venv and installs the Python packages
#   4. optionally downloads the two recommended AI models (one-time, ~4 GB, from huggingface.co)
#   5. launches the app
#
# Flags: --no-models  skip the model download prompt     --no-launch  don't open the app at the end
#        --yes        answer yes to every prompt (non-interactive)
set -e
DIR="$(cd "$(dirname "$0")" && pwd)"
cd "$DIR"
export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"

YES=0; MODELS=1; LAUNCH=1
for a in "$@"; do
  case "$a" in
    --yes) YES=1 ;;
    --no-models) MODELS=0 ;;
    --no-launch) LAUNCH=0 ;;
  esac
done

bold() { printf "\033[1m%s\033[0m\n" "$*"; }
ask() {  # ask "question" -> returns 0 for yes
  [ "$YES" = 1 ] && return 0
  printf "%s [Y/n] " "$1"; read -r r; [[ -z "$r" || "$r" =~ ^[Yy] ]]
}

bold "Video Translator setup"
echo "Folder: $DIR"

# 1. quarantine (files downloaded via Slack/browser are flagged; this lets Video Translator.app open normally)
xattr -dr com.apple.quarantine "$DIR" 2>/dev/null || true

# 2. tools
if ! command -v brew >/dev/null 2>&1; then
  echo
  echo "Homebrew is required (it provides Python and ffmpeg)."
  # Only offered interactively: the official installer asks for your Mac password.
  if [ "$YES" = 0 ] && ask "Install Homebrew now with the official installer from https://brew.sh?"; then
    /bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"
    for b in /opt/homebrew/bin/brew /usr/local/bin/brew; do
      [ -x "$b" ] && eval "$("$b" shellenv)" && break
    done
  fi
  if ! command -v brew >/dev/null 2>&1; then
    echo "Install Homebrew from https://brew.sh , then run this setup again."
    exit 1
  fi
fi

find_python() {
  for cand in python3.14 python3.13 python3.12 python3.11 python3.10 python3; do
    p="$(command -v "$cand" 2>/dev/null || true)"
    [ -z "$p" ] && continue
    [ "$p" = "/usr/bin/python3" ] && continue     # Apple's Python is too old
    minor=$("$p" -c 'import sys; print(sys.version_info[1] if sys.version_info[0]==3 else 0)' 2>/dev/null || echo 0)
    if [ "$minor" -ge 10 ]; then echo "$p"; return 0; fi
  done
  return 1
}

PY="$(find_python || true)"
if [ -z "$PY" ]; then
  echo "Python 3.10+ not found."
  if ask "Install it now with 'brew install python'?"; then brew install python; PY="$(find_python || true)"; fi
  [ -z "$PY" ] && { echo "Still no suitable Python. Aborting."; exit 1; }
fi
echo "Python: $PY ($("$PY" --version 2>&1))"

if ! command -v ffmpeg >/dev/null 2>&1; then
  echo "ffmpeg not found."
  if ask "Install it now with 'brew install ffmpeg'?"; then brew install ffmpeg; fi
  command -v ffmpeg >/dev/null 2>&1 || { echo "ffmpeg is required. Aborting."; exit 1; }
fi
echo "ffmpeg: $(command -v ffmpeg)"

# 3. virtualenv + packages
if [ ! -x .venv/bin/python ]; then
  echo "Creating virtual environment…"
  "$PY" -m venv .venv
fi
.venv/bin/python -m pip install --quiet --upgrade pip
ARCH="$(uname -m)"
echo "Installing Python packages ($ARCH)…"
if [ "$ARCH" = "arm64" ] && [ -f requirements.lock ]; then
  .venv/bin/python -m pip install --quiet -r requirements.lock \
    || { echo "Locked versions failed, trying latest…"; .venv/bin/python -m pip install --quiet -r requirements.txt; }
elif [ "$ARCH" = "x86_64" ] && [ -f requirements-intel.txt ]; then
  echo "(Intel Mac: using older torch/transformers that still ship Intel wheels — needs Python 3.10–3.12)"
  .venv/bin/python -m pip install --quiet -r requirements-intel.txt
else
  .venv/bin/python -m pip install --quiet -r requirements.txt
fi
.venv/bin/python -c "import video_translator.app" || { echo "Install check failed."; exit 1; }
bold "Packages installed."

# 4. models
if [ "$MODELS" = 1 ]; then
  echo
  echo "Video Translator needs two AI models, downloaded once from huggingface.co (~4 GB total):"
  echo "  • Distil-Whisper Large v3  (speech recognition, 1.5 GB)"
  echo "  • NLLB-200 600M            (English → 11 languages translation, 2.5 GB)"
  echo "This is the only time the app uses the internet. Only model files are downloaded;"
  echo "your videos and text never leave this Mac. You can also do this later inside the app."
  if ask "Download them now?"; then
    .venv/bin/python -m video_translator.models download distil-large-v3 nllb-600m | grep -E 'DONE|ERROR|Downloading' || true
    .venv/bin/python -m video_translator.models status | grep -E 'distil-large-v3|nllb-600m'
  fi
fi

# 5. launch
echo
bold "Setup complete."
echo "Launch any time by double-clicking "Video Translator.app" or running ./run.sh"
if [ "$LAUNCH" = 1 ]; then
  open "$DIR/Video Translator.app" 2>/dev/null || ./run.sh &
fi
