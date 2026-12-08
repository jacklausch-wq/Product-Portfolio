# Heimdall Sensor — Android edge harvester (Component 1)

The **edge harvester** of the Heimdall passive signal & drone-tracking ecosystem. A phone runs
a persistent foreground service that continuously scans **Wi-Fi**, **BLE** and **cellular** RF,
decodes **OpenDroneID / ASTM F3411 Remote ID** drone beacons in real time, buffers everything
to a local Room database stamped with GPS, and uploads batches to the Heimdall backend
**only over Wi-Fi**.

> Kotlin · minSdk 31 (Android 12) · targetSdk 34 · Jetpack Compose · Room · WorkManager ·
> osmdroid · Retrofit + Moshi · FusedLocationProvider

---

## Jed 2 (this clone)

- **Installs next to the original:** `applicationId = com.heimdall.sensor.jed2` (the Kotlin
  `namespace` is still `com.heimdall.sensor`, so no package renames), app name **Jed 2**, versionName `2.0.0`.
  Provider authorities use `${applicationId}`, so nothing collides with the original Jed.
- **Remote IDs are hashed on-device** (`opendroneid/RidHash.kt`) at the single choke point
  `DroneTracker`, before anything is shown, stored, alerted on or uploaded. Serial →
  `<mfr>-<hex12>` (e.g. `1581-c0d334f91ece`, keeping the non-identifying CTA-2063-A manufacturer code
  so `make` still resolves) or `RID-<hex12>`; operator ID → `OP-<hex12>`. `hex12` = first 12 hex chars of
  HMAC-SHA256(key `jed-rid-v1`, `trim().uppercase()`); already-hashed values pass through. Must match
  the desktop TypeScript implementation byte for byte (vectors in `RidHashTest`). Self-ID free text is not hashed.
- **Tabs:** **Drones** (status header + Start/Stop + upload, search by ID/make/operator/self-ID, sort
  Nearest/Newest/Strongest, expandable cards with distance/compass, live "seen N s ago", stale dimming
  after 60 s, "Show on map") · **Map** (centers once, then free panning; recenter-on-me + fit-all
  buttons; You/Drone/Pilot legend; tap a drone for its info window) · Devices · Cameras · Settings.
  Drone alerts deep-link to the Drones tab with that drone expanded.
- **Backend URL:** enter the phone upload address shown bottom-right in the Jed desktop app; a bare
  `192.168.1.50:8000` is accepted (`http://` and the trailing `/` are added).
- Built APK: `~/Desktop/jed2-sensor.apk` (`./gradlew testDebugUnitTest assembleDebug`).

---

## Build & install (verified — produces `app-debug.apk`)

Built and signed successfully with the CLI toolchain below (no Android Studio needed).

```bash
# One-time toolchain (Homebrew, no sudo):
brew install openjdk@17 gradle
brew install --cask android-commandlinetools
export JAVA_HOME="$(brew --prefix openjdk@17)/libexec/openjdk.jdk/Contents/Home"
export ANDROID_HOME="$HOME/Library/Android/sdk"
yes | sdkmanager --sdk_root="$ANDROID_HOME" --licenses
sdkmanager --sdk_root="$ANDROID_HOME" "platform-tools" "platforms;android-34" "build-tools;34.0.0"

# Build:
cd android
echo "sdk.dir=$ANDROID_HOME" > local.properties
gradle wrapper --gradle-version 8.7 --distribution-type bin   # first time only
./gradlew assembleDebug
# -> app/build/outputs/apk/debug/app-debug.apk  (~60 MB, debug-signed, installable)
```

**Install to a phone:**
- USB: enable Developer Options → USB debugging, then `adb install -r app/build/outputs/apk/debug/app-debug.apk`
- Or transfer the `.apk` to the phone (Drive/email/USB) and tap it; allow "install unknown apps".

**Make it reach the backend:** the compiled-in default backend URL is `http://10.0.2.2:8000/` (emulator
loopback). On a **real phone**, open the app's **Settings** and set it to your machine's LAN IP, e.g.
`http://<your-mac-lan-ip>:8000/`, with the phone on the same Wi-Fi. `usesCleartextTraffic=true` is set so
plain-HTTP uploads work in the lab (use TLS for anything real). Without a backend the sensor still scans,
detects drones, buffers locally, and alerts — upload just no-ops until it can reach one.

---

## What it does

1. **Foreground service** (`service/ScanForegroundService`) hosts every scan loop with a visible,
   ongoing notification and `foregroundServiceType="location"`, so collection survives screen-lock.
2. **Scanners** (`scan/`) — each hit is written to Room stamped with the current GPS fix,
   accuracy and an ISO-8601 UTC timestamp:
   - `WifiScanner` — `WifiManager.startScan()` + a `SCAN_RESULTS_AVAILABLE_ACTION` receiver → SSID, BSSID, RSSI, frequency.
   - `BleScanner` — continuous `BluetoothLeScanner` low-latency scan → name, MAC, RSSI, **raw advertisement bytes**.
   - `CellScanner` — `TelephonyManager.getAllCellInfo()` → Cell ID, TAC/LAC, dBm, RAT (LTE / 5G NR / WCDMA / GSM).
3. **OpenDroneID parser** (`opendroneid/`) routes every BLE advertisement through a real
   ASTM F3411 Bluetooth-4-Legacy decoder (see *OpenDroneID coverage* below). A decoded Remote ID
   becomes a `DRONE` signal with nested drone/pilot telemetry and fires a proximity alert.
4. **Room buffer** (`data/`) — `SignalEntity` mirrors the ingest `signals` DTO 1:1 (drone fields flattened, nullable).
5. **Wi-Fi-only sync** (`sync/UploadWorker` via WorkManager) — batches, POSTs to `/api/v1/ingest`,
   and **deletes local rows only on HTTP 200**.
6. **Proximity alert engine** (`alert/ProximityAlertManager`) — high-priority notification channel
   with continuous haptics + an alarm-tone audio ping, plus map overlay pins for the drone and pilot.
7. **Drones + Map** (`ui/DronesScreen`, `ui/MapScreen`, osmdroid) — searchable drone list; phone position + drone/pilot markers.
8. **Permissions flow** (`ui/Permissions` + `MainActivity`) — runtime request with a rationale screen.
9. **Settings** (`ui/SettingsScreen`) — backend base URL, ingest token, sensor_id / label (DataStore).

---

## Build & run (Android Studio)

This machine has no Android SDK, so the project ships **without** the `gradlew` wrapper JAR.

1. Open the `android/` folder in **Android Studio** (Koala / Ladybug or newer). It will import the
   Gradle Kotlin-DSL project and **regenerate the Gradle wrapper automatically**.
   - CLI alternative (with a local Gradle 8.7+): `cd android && gradle wrapper && ./gradlew assembleDebug`
2. Provide an SDK location: Android Studio writes `local.properties` (`sdk.dir=...`) for you.
3. Select a **physical device** running Android 12+ (BLE/Wi-Fi/cell scanning does not work on emulators),
   then Run. Grant all permissions on the rationale screen.

### Point it at the backend

Defaults live in `app/build.gradle.kts` (`buildConfigField`) and can be overridden at runtime on the
**Settings** tab:

| Setting | Default | Notes |
|---|---|---|
| Backend base URL | `http://10.0.2.2:8000/` | `10.0.2.2` = host loopback from the emulator. Use the LAN IP of the machine running the backend for a physical device, e.g. `http://192.168.1.50:8000/`. |
| Username / Password | (none) | A Jed account created by an admin in the desktop app (👥). Sent as HTTP Basic auth. |
| Sensor ID | `phone-alpha` | Unique per device. |
| Sensor label | `Phone_Sensor_Alpha` | Human name. |

> Cleartext HTTP to `10.0.2.2` works in debug. For a real deployment use HTTPS (or add a
> `network-security-config` cleartext allow-list for your backend host).

---

## The Wi-Fi-only upload gate (enforced at two levels)

1. **Constraint (level a)** — `UploadScheduler` schedules `UploadWorker` with
   `Constraints(NetworkType.UNMETERED)`, so WorkManager will not even run the job on a metered
   (typically cellular) network.
2. **Hard runtime check (level b)** — inside `UploadWorker.doWork()`, `NetworkGate.isOnWifi()`
   re-verifies via `ConnectivityManager` / `NetworkCapabilities` that the active network
   `hasTransport(TRANSPORT_WIFI)` **and** `!hasTransport(TRANSPORT_CELLULAR)` **and** has validated
   internet. It is re-checked before **every** batch. If that fails the worker returns
   `Result.retry()` and uploads **nothing** — cellular can never exfiltrate, even if the constraint
   is loosened or the network flips mid-drain.

Local rows are deleted (`deleteByIds`) **only** after the backend returns HTTP 200 for that batch.

---

## OpenDroneID coverage (`opendroneid/`)

`OpenDroneIdParser` is a real decoder of the **ASTM F3411 / OpenDroneID Bluetooth 4 Legacy
Advertising** transport:

- Walks the AD structures from `ScanRecord.getBytes()`, finds **Service Data / UUID `0xFFFA`** with
  the ODID application code **`0x0D`**, skips the message counter, and decodes the 25-byte message(s).
- **Decoded messages:** Basic ID (`0x0` → ID type / UA type / serial), Location/Vector
  (`0x1` → lat, lng, geodetic + pressure altitude, horizontal/vertical speed, track direction,
  timestamp), System (`0x4` → operator/pilot lat-lng), Self-ID (`0x3`), Operator-ID (`0x5`), and
  **Message Pack (`0xF`)** containers. Authentication (`0x2`) is surfaced raw but not fully decoded.
- Correct ODID scaling: lat/lng int32 × 1e-7°, altitude `raw*0.5 − 1000` m, speed multiplier
  (`*0.25` / `*0.75 + 63.75`), E/W direction segment (`+180°`).
- `DroneTracker` remembers the latest Basic-ID / Location / System per broadcasting MAC and **merges
  frames** (legacy sends one message per advert), emitting a `DroneDetection` once a plottable
  position exists — enriched with serial + pilot when available. Verified by
  `app/src/test/java/com/heimdall/sensor/opendroneid/OpenDroneIdParserTest.kt`.

**Not yet covered vs. upstream `opendroneid/receiver-android`:** Bluetooth 5 Long-Range / Extended
Advertising, Wi-Fi NAN, Wi-Fi Beacon (vendor-specific IE), and multi-page Authentication reassembly.
`OpenDroneIdParser.parseAdvertisement()` has a clearly marked **drop-in point** — port
`Constants.java` / `OpenDroneIdParser.java` from receiver-android behind that function and the rest
of the app is unaffected (callers only depend on the returned `List<OdidMessage>`).

---

## Permissions & why

| Permission | Why |
|---|---|
| `ACCESS_FINE_LOCATION` / `ACCESS_COARSE_LOCATION` | Stamp every signal with GPS; required for Wi-Fi/BLE scan results. |
| `BLUETOOTH_SCAN` / `BLUETOOTH_CONNECT` | Discover BLE adverts (incl. Remote ID) and read device names. |
| `NEARBY_WIFI_DEVICES` (33+) | Run Wi-Fi scans without coarse-location coupling. |
| `ACCESS_WIFI_STATE` / `CHANGE_WIFI_STATE` | Trigger scans and read results. |
| `ACCESS_NETWORK_STATE` | The hard Wi-Fi upload gate. |
| `READ_PHONE_STATE` | Enumerate serving + neighbor cells. |
| `POST_NOTIFICATIONS` (33+) | Persistent scan notification + drone alerts. |
| `VIBRATE` | Continuous haptic on drone detection. |
| `FOREGROUND_SERVICE` / `FOREGROUND_SERVICE_LOCATION` | Keep scanning + GPS alive on screen-lock. |
| `INTERNET` | Upload batches over Wi-Fi. |

`BLUETOOTH_SCAN` intentionally does **not** set `neverForLocation`: this app derives location
intelligence and needs full scan results.

---

## Project layout

```
android/
├── settings.gradle.kts · build.gradle.kts · gradle.properties
├── gradle/wrapper/gradle-wrapper.properties        (run `gradle wrapper` to add the JAR/scripts)
├── app/
│   ├── build.gradle.kts · proguard-rules.pro
│   └── src/
│       ├── main/AndroidManifest.xml
│       ├── main/res/…                                (icons, strings, theme, backup rules)
│       ├── main/java/com/heimdall/sensor/
│       │   ├── HeimdallApp.kt · SensorState.kt · Time.kt · Hex.kt
│       │   ├── config/   SettingsStore (DataStore) + SensorConfig
│       │   ├── data/     SignalEntity · SignalDao · HeimdallDatabase · Converters · SignalRepository
│       │   ├── location/ LocationProvider (FusedLocation) · PhoneFix
│       │   ├── net/      Dtos (Moshi) · IngestApi (Retrofit) · ApiClientFactory · NetworkGate
│       │   ├── opendroneid/ OdidMessages · OpenDroneIdParser · DroneTracker · DroneDetection · RidHash
│       │   ├── scan/     WifiScanner · BleScanner · CellScanner
│       │   ├── alert/    ProximityAlertManager (channels · haptics · audio · banners)
│       │   ├── sync/     UploadWorker · UploadScheduler
│       │   ├── service/  ScanForegroundService
│       │   └── ui/       MainActivity · AppViewModel · Drones/Map/Devices/Cameras/Settings screens · Permissions · theme/
│       └── test/java/com/heimdall/sensor/opendroneid/{OpenDroneIdParserTest,RidHashTest}.kt
```

## Known gaps a developer should finish

- **Offline tiles:** `MapScreen` uses osmdroid MAPNIK online tiles; point it at a local XYZ/MBTiles
  archive for true field-offline use.
- **OpenDroneID transports:** add BT5 Extended, Wi-Fi NAN/Beacon, and AUTH reassembly from
  receiver-android at the marked drop-in point.
- **Wi-Fi scan throttling:** Android throttles `startScan()` (~4 scans / 2 min foreground); the
  service paces at 30 s. Consider `WifiManager.ScanResultsCallback` and honoring `EXTRA_RESULTS_UPDATED`.
- **Boot restart:** `RECEIVE_BOOT_COMPLETED` is declared but no `BootReceiver` is wired up — add one
  to auto-restart the service after reboot if desired.
- **TLS:** ship HTTPS + certificate config before any non-lab deployment.
- **Gradle wrapper JAR** is intentionally absent — generate with `gradle wrapper` or let Android Studio do it.
