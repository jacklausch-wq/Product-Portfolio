# Jed 2

**Passive drone Remote ID tracker: an Android sensor app plus a macOS desktop console.**
Phones listen for the Remote ID broadcasts drones are required to send (ASTM F3411 / OpenDroneID,
over Bluetooth and Wi-Fi beacons) and decode where the drone is, how high it is, which way it's
heading and where its pilot is standing. They upload over Wi-Fi to a small backend on your computer.
The desktop app plots every drone on a map, keeps its history, and lets you search it.

Every drone ID is **hashed on the phone** before it is shown, stored or uploaded, so serial numbers
never leave the device.

## What's in the box

| Part | What it is | Folder |
|---|---|---|
| **Phone app** ("Jed 2") | Android 12+. Scans in the background, buzzes when a drone appears ("320 m NE of you"), and has a searchable drone list, a map and Wi-Fi-only upload | [`android/`](android/) · [download APK](https://github.com/jacklausch-wq/Product-Portfolio/releases/download/jed2-v2.0.0/jed2-sensor.apk) |
| **Desktop app** | Electron + React + Leaflet. Map, drone finder, per-drone history, time scrubber, CSV/JSON export, user accounts | [`desktop/`](desktop/) |
| **Backend** | FastAPI + PostGIS in Docker, on port 8000. Every route needs a login | [`backend/`](backend/), schema in [`contract/`](contract/) |

## Features

- **Drone finder** (desktop): search by drone ID, maker or which phone saw it. Press `/` or ⌘F to focus the search box and Enter to jump to the first match. Sort by latest, most seen or maker.
- **Click a drone** to see its full sighting history, its height above ground, its speed, its direction of travel (drawn as a ray on the map), and the pilot's location tethered to the drone.
- **Phone upload address in the corner:** the desktop shows exactly what to type into the phone (e.g. `http://192.168.1.50:8000`) and updates when your network changes. Hide it with ✕ and bring it back with 📱.
- **Phone Drones tab:** live list sorted by nearest, newest or strongest signal. Tap a drone for details, then use *Show on map*. Drones not seen for a minute are dimmed.
- **Accounts:** the admin creates usernames and passwords in the desktop app (👥). Each detection is labelled with the account whose phone saw it.

## Remote ID hashing

```
hex12    = HMAC-SHA256(key "jed-rid-v1", UPPERCASE(trim(id)))[:12]
drone    = "<maker code>-<hex12>"   e.g. 1581-c0d334f91ece   (1581 = DJI; unknown makers → "RID-<hex12>")
operator = "OP-<hex12>"
```
The same function runs in `android/.../opendroneid/RidHash.kt`, `desktop/src/ridHash.ts` and
`desktop/scripts/export-snapshot.mjs`, and is unit-tested against the same vectors. It's
idempotent, and the desktop also hashes any raw IDs it finds in the backend. The 4-character maker
code is kept so "DJI" still shows.

> The key is published here, so the hash stops IDs from being *displayed* or exported. It can't
> stop someone who has this source from brute-forcing a serial. For a private deployment, change
> `jed-rid-v1` in all three files and rebuild.

## Install (macOS)

You need [Docker Desktop](https://www.docker.com/products/docker-desktop/) and Node.js
(`brew install node`). Then:

```bash
git clone https://github.com/jacklausch-wq/Product-Portfolio.git
cd "Product-Portfolio/Jed 2"
./setup.sh      # one time: random passwords → backend/.env, builds the backend, installs the desktop app
./run.sh        # every time: starts the backend and opens the desktop app
```

`setup.sh` prints your admin login and saves it to `backend/ADMIN-PASSWORD.txt`. Change it with 🔑
after you sign in.

**Phone:**
1. Download [`jed2-sensor.apk`](https://github.com/jacklausch-wq/Product-Portfolio/releases/download/jed2-v2.0.0/jed2-sensor.apk) on the phone and allow "install unknown apps".
2. Grant the permissions it asks for.
3. In **Settings**, enter the address from the desktop's corner and a username/password made in 👥.
4. Tap **Start scanning**.
5. For dense drone tracks, turn **Developer options → Wi-Fi scan throttling** off.

To build the APK yourself, see [`android/README.md`](android/README.md).

## Security notes

- Uploads use plain HTTP on your local network. Keep the backend on a trusted Wi-Fi, or put the
  computer and phones on [Tailscale](https://tailscale.com); the desktop shows the Tailscale
  address too. **Don't port-forward 8000 to the internet.**
- Postgres only listens on `127.0.0.1`. Batches and request sizes are capped, and inputs are validated.
- Port in use? Use `JED_PORT=8010 ./run.sh`, then set ⚙ → Backend URL to `http://localhost:8010` in the desktop app.
- Only collect where it's legal for you to do so. Remote ID is a public broadcast, but local laws on
  recording it vary.
