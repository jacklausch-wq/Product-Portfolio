#!/bin/zsh
# Builds "dist/Video Translator-<version>.zip" — source + launcher + sample video, no .venv, no models (~10 MB).
# Teammates: unzip, then run  ./setup.sh  inside the folder.
set -e
DIR="$(cd "$(dirname "$0")" && pwd)"
cd "$DIR"
VERSION="$(.venv/bin/python -c 'import video_translator; print(video_translator.__version__)' 2>/dev/null || grep -o '[0-9.]*' video_translator/__init__.py | head -1)"
STAGE="$(mktemp -d)/Video Translator"
mkdir -p "$STAGE" dist
rsync -a --exclude '.venv' --exclude '__pycache__' --exclude '*.pyc' --exclude '.DS_Store' \
      --exclude 'dist' --exclude 'setup.log' --exclude 'tests/example_output' --exclude 'tests/out*' \
      --exclude '.claude' --exclude '.vscode' --exclude '.git' \
      ./ "$STAGE/"
rm -f "dist/Video Translator-$VERSION.zip"
# ditto keeps executable bits and the .app bundle intact; Finder's Archive Utility restores them.
ditto -c -k --norsrc --noextattr --keepParent "$STAGE" "dist/Video Translator-$VERSION.zip"
rm -rf "$(dirname "$STAGE")"
ls -lh "dist/Video Translator-$VERSION.zip"
echo "Built dist/Video Translator-$VERSION.zip"
