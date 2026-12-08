#!/bin/zsh
# Start the Jed 2 backend (if needed) and open the desktop app.
DIR="$(cd "$(dirname "$0")" && pwd)"
cd "$DIR"
[[ -f backend/.env && -d desktop/node_modules ]] || { echo "Run ./setup.sh first."; exit 1; }
docker info >/dev/null 2>&1 || { open -a Docker; for i in {1..60}; do docker info >/dev/null 2>&1 && break; sleep 2; done; }
(cd backend && docker compose up -d)
cd desktop && exec env -u ELECTRON_RUN_AS_NODE npm run electron:dev
