# Heimdall — Desktop Control App (Component 3)

Analyst console for the Heimdall passive signal & drone-tracking ecosystem. It reads
the FastAPI backend's read-only query API and renders a live geographic + tabular
picture with a time-travel scrubber.

Built with **Vite + React + TypeScript**, **Leaflet** (`react-leaflet` v4) for mapping,
**AG Grid** for the data grid, and an **Electron** shell so the same app runs as a native
desktop window or in a plain browser.

## Features

- **Time-Travel Scrubbing** — dual-handle range slider pinned at the bottom. Dragging it
  sets the `start_time`/`end_time` window sent to the API and debounced-re-queries the map
  and grid. Prev/next-day navigation and AM/PM/Full-day presets. Defaults to the seeded day
  (2026-07-07 UTC).
- **Geographic Tracking Map**
  - Phone-sensor **breadcrumb trail** (Leaflet polyline, ordered by timestamp, one per sensor).
  - Wi-Fi / BLE / Cell device markers are **clustered**; hover for a tooltip, click for full
    hardware details (identifier, entity name, RSSI, class, timestamp).
  - **Drone encounters are highlighted** with a high-contrast red flight-path polyline
    (white casing beneath), a pulsing red diamond drone marker, and a distinct amber pilot
    marker joined to its drone by a thin amber tether. Always drawn above clusters.
- **Tabular Data Studio** (AG Grid) — every returned signal, sortable (incl. by signal
  strength), global quick-filter, and one-click **CSV** and **JSON** export (exports respect
  the active filter + sort). Collapsible / drag-resizable bottom panel.
- **Filter bar** — DRONE / WIFI / BLE / CELL / ALL, plus a live summary readout
  (total records, unique drones, sensor coverage) wired to the API `summary`.
- **Configurable backend** — defaults to `http://localhost:8000`; override with the
  `VITE_API_BASE` env var or the in-app Settings (⚙) input (persisted to `localStorage`).
- Handles loading / empty / error states everywhere.

## Requirements

- Node 22+, npm 10+
- The Heimdall backend reachable (default `http://localhost:8000`).

## Getting started

```bash
cd desktop
npm install
```

### Run in the browser (Vite dev server)

```bash
npm run dev
# open http://localhost:5173
```

### Run as a desktop app (Electron shell)

```bash
npm run electron:dev
```

This starts Vite and, once it's up, launches Electron pointing at the dev server
(hot reload works). To run Electron against a production build instead:

```bash
npm run electron:build
```

### Production web build

```bash
npm run build      # type-checks (tsc --noEmit) then builds to dist/
npm run preview    # serve the built bundle at http://localhost:4173
```

## Pointing at a different backend

Any of the following (highest precedence first):

1. **In-app Settings** — click the ⚙ in the top bar, enter a base URL, Apply. Persists in
   `localStorage`.
2. **Env var** — create `.env` (see `.env.example`):
   ```
   VITE_API_BASE=http://my-host:8000
   ```
3. Falls back to `http://localhost:8000`.

The app calls `GET {base}/api/v1/query/spatial-temporal` and `GET {base}/api/v1/sensors`.
The backend sends `Access-Control-Allow-Origin: *`, so browser use works without a proxy.

## Project layout

```
desktop/
├── electron/
│   ├── main.js            # BrowserWindow: dev-server in dev, dist/index.html in prod
│   └── preload.js         # exposes window.heimdall (contextIsolation on)
├── src/
│   ├── api.ts             # typed fetch client + API base resolution
│   ├── types.ts           # types mirroring the OpenAPI contract
│   ├── theme.ts           # shared signal-color system
│   ├── utils.ts           # time formatting + file download helpers
│   ├── leafletIconFix.ts  # bundles Leaflet's default marker assets
│   ├── App.tsx            # state, debounced querying, layout
│   ├── main.tsx           # entry (StrictMode intentionally off for react-leaflet)
│   ├── index.css          # control-room dark theme
│   └── components/
│       ├── TopBar.tsx        # filters + summary + settings
│       ├── TrackingMap.tsx   # Leaflet map, trails, clusters, drone/pilot layers
│       ├── DataStudio.tsx    # AG Grid + quick-filter + CSV/JSON export
│       ├── TimeScrubber.tsx  # rc-slider dual-handle time window
│       └── mapIcons.ts       # divIcon factories (device/drone/pilot)
├── index.html
├── vite.config.ts         # base:'./' so Electron can load over file://
├── tsconfig.json / tsconfig.node.json
└── package.json
```

## Notes

- Base map tiles are Esri **Dark Gray Canvas** (keyless; CARTO now needs a key) to suit the dark
  control-room aesthetic; Esri/OSM attribution is shown on the map.
- `React.StrictMode` is deliberately omitted in `main.tsx` — its dev double-mount makes
  react-leaflet throw "Map container is already initialized".
