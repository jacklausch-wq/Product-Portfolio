# Jed 2 — instructions for Claude Code

Drone Remote ID tracker: `android/` (Kotlin/Compose sensor app), `desktop/` (Electron + React + Leaflet),
`backend/` (FastAPI + PostGIS, Docker), `contract/` (schema + OpenAPI; change the data model there first).

## Setup (what the user wants)
1. `./setup.sh` — idempotent. Needs Docker Desktop and Node. Creates `backend/.env` with random
   secrets (never commit it), builds the backend on :8000, runs `npm install` in `desktop/`.
2. `./run.sh` — opens the desktop app. Always launch Electron with `env -u ELECTRON_RUN_AS_NODE`
   (an inherited ELECTRON_RUN_AS_NODE breaks `app.isPackaged`).
3. Verify: `curl localhost:8000/healthz` → `{"status":"ok","db":true}`.

## Hard constraints
- Remote IDs are hashed with the SAME function in `android/.../opendroneid/RidHash.kt`,
  `desktop/src/ridHash.ts` and `desktop/scripts/export-snapshot.mjs`. Change all three together and
  keep `RidHashTest` vectors passing. Never display, log, store or export a raw serial.
- No hard-coded passwords, IPs or locations. Secrets come only from `backend/.env`.
- Every backend route requires HTTP Basic auth; don't add unauthenticated data routes.

## Build the APK
`cd android && export JAVA_HOME="$(brew --prefix openjdk@17)/libexec/openjdk.jdk/Contents/Home" ANDROID_HOME="$HOME/Library/Android/sdk" && echo "sdk.dir=$ANDROID_HOME" > local.properties && ./gradlew testDebugUnitTest assembleDebug`
