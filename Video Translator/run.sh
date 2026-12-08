#!/bin/zsh
DIR="$(cd "$(dirname "$0")" && pwd)"
cd "$DIR"
if [ ! -x .venv/bin/python ]; then
  echo "First run: installing dependencies..."
  ./setup.sh
fi
export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"
exec .venv/bin/python -m video_translator.app "$@"
