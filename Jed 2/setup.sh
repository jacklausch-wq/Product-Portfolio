#!/bin/zsh
# Jed 2 one-time setup: backend (Docker) + desktop app (npm). Safe to re-run.
set -e
DIR="$(cd "$(dirname "$0")" && pwd)"
cd "$DIR"
say() { print -P "%F{cyan}==>%f $1"; }
die() { print -P "%F{red}✗%f $1"; exit 1; }

xattr -dr com.apple.quarantine . 2>/dev/null || true

# 1. Prerequisites
command -v docker >/dev/null || die "Docker Desktop is required: https://www.docker.com/products/docker-desktop/ — install it, open it once, then re-run ./setup.sh"
if ! docker info >/dev/null 2>&1; then
  say "Starting Docker Desktop…"
  open -a Docker || true
  for i in {1..60}; do docker info >/dev/null 2>&1 && break; sleep 2; done
  docker info >/dev/null 2>&1 || die "Docker isn't running. Open Docker Desktop, wait for it to say 'running', then re-run ./setup.sh"
fi
command -v npm >/dev/null || die "Node.js is required. Install it with:  brew install node   (or from https://nodejs.org), then re-run ./setup.sh"

# 2. Secrets (first run only) — random DB password + random admin password, never committed.
if [[ ! -f backend/.env ]]; then
  say "Creating backend/.env with random passwords…"
  ADMIN_PW="$(openssl rand -base64 18 | tr -dc 'A-Za-z0-9' | head -c 16)"
  umask 077
  cat > backend/.env <<ENV
POSTGRES_PASSWORD=$(openssl rand -hex 24)
ADMIN_USER=admin
ADMIN_PASSWORD=$ADMIN_PW
ENV
  print "username: admin\npassword: $ADMIN_PW" > backend/ADMIN-PASSWORD.txt
  umask 022
fi

# 3. Backend: PostGIS + API on :8000
if lsof -nP -iTCP:8000 -sTCP:LISTEN >/dev/null 2>&1 && ! docker compose -f backend/docker-compose.yml ps --status running 2>/dev/null | grep -q api; then
  die "Port 8000 is already in use by something else. Stop it, then re-run ./setup.sh"
fi
say "Building and starting the backend (first time takes a few minutes)…"
(cd backend && docker compose up -d --build)
say "Waiting for the API…"
for i in {1..60}; do curl -fs http://localhost:8000/healthz >/dev/null 2>&1 && break; sleep 2; done
curl -fs http://localhost:8000/healthz >/dev/null 2>&1 || die "Backend didn't come up. See: cd backend && docker compose logs api"

# 4. Desktop app
say "Installing desktop app packages…"
(cd desktop && npm install --no-audit --no-fund)

print -P "\n%F{green}✓ Jed 2 is set up.%f"
print "  Admin login:   $(tr '\n' ' ' < backend/ADMIN-PASSWORD.txt)  (also in backend/ADMIN-PASSWORD.txt — change it with 🔑 after signing in)"
print "  Start it:      ./run.sh"
print "  Phone app:     https://github.com/jacklausch-wq/Product-Portfolio/releases/download/jed2-v2.0.0/jed2-sensor.apk"
