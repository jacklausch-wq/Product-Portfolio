#!/bin/zsh
# Video Translator one-step installer.
#
#   zsh -c "$(curl -fsSL https://raw.githubusercontent.com/jacklausch-wq/Product-Portfolio/main/Video%20Translator/install.sh)"
#
# Downloads the app from GitHub into ~/Applications/Video Translator (override with VT_DEST=...),
# then runs setup.sh, which installs everything else it needs:
#   Homebrew (if missing, with your OK) → Python 3 + ffmpeg → Python packages in a private .venv
#   → the speech + translation models (~4 GB, one time) → launches the app.
# Re-running it updates the app in place and keeps the installed packages and models.
set -e
REPO="jacklausch-wq/Product-Portfolio"
BRANCH="main"
DEST="${VT_DEST:-$HOME/Applications/Video Translator}"

echo "Downloading Video Translator…"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
curl -fsSL "https://codeload.github.com/$REPO/tar.gz/refs/heads/$BRANCH" -o "$TMP/src.tgz"
tar -xzf "$TMP/src.tgz" -C "$TMP"
SRC="$TMP/Product-Portfolio-$BRANCH/Video Translator"
[ -d "$SRC" ] || { echo "Download did not contain the app folder."; exit 1; }

mkdir -p "$DEST"
rsync -a --exclude '.venv' "$SRC/" "$DEST/"
xattr -dr com.apple.quarantine "$DEST" 2>/dev/null || true
echo "Installed to: $DEST"

cd "$DEST"
# Read prompts from the keyboard even if this script itself was piped in.
if { true < /dev/tty; } 2>/dev/null; then
  ./setup.sh "$@" < /dev/tty
else
  ./setup.sh "$@"
fi
