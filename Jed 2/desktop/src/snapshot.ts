// Standalone-snapshot support. When scripts/export-snapshot.mjs bakes data into the
// single-file build, it defines window.__JED_SNAPSHOT__ and api.ts answers every query
// from here instead of fetch() — so the exported HTML behaves like the live app
// (time scrubber, filters, selection footprints) with no backend at all.
//
// The aggregation below is a faithful port of backend/app/routers/query.py:/entities;
// keep the two in sync if the entity contract changes.

import type {
  EntitiesResult,
  Entity,
  EstimatedLocation,
  FilterType,
  SignalRecord,
  SpatialTemporalResult,
} from './types';

/** Static per-device identity decoded server-side at export time (vendor/category/model). */
export interface SnapshotEnrichment {
  vendor?: string | null;
  category?: string | null;
  model?: string | null;
  details?: Record<string, unknown> | null;
}

export interface JedSnapshot {
  exported_at: string;
  note?: string;
  records: SignalRecord[];
  /** Keyed by `${signal_class}|${identifier}` from a full-range /query/entities dump. */
  enrichment: Record<string, SnapshotEnrichment>;
}

declare global {
  interface Window {
    __JED_SNAPSHOT__?: JedSnapshot;
  }
}

export function getSnapshot(): JedSnapshot | null {
  return typeof window !== 'undefined' ? window.__JED_SNAPSHOT__ ?? null : null;
}

interface SnapshotQuery {
  startTime: string;
  endTime: string;
  filterType?: FilterType;
  identifier?: string;
  limit?: number;
}

/** Mirror of the backend's per-query aggregation cap. */
const BASE_CAP = 60000;

function filterRecords(snap: JedSnapshot, q: SnapshotQuery): SignalRecord[] {
  const start = Date.parse(q.startTime);
  const end = Date.parse(q.endTime);
  const rows = snap.records.filter((r) => {
    const ts = Date.parse(r.timestamp);
    if (Number.isNaN(ts) || ts < start || ts > end) return false;
    if (q.filterType && q.filterType !== 'ALL' && r.signal_class !== q.filterType) return false;
    if (q.identifier && r.identifier !== q.identifier) return false;
    return true;
  });
  rows.sort((a, b) => Date.parse(b.timestamp) - Date.parse(a.timestamp));
  return rows;
}

export function snapshotSpatialTemporal(
  snap: JedSnapshot,
  q: SnapshotQuery
): SpatialTemporalResult {
  const rows = filterRecords(snap, q).slice(0, q.limit ?? 500);
  const drones = new Set<string>();
  const sensors = new Set<string>();
  for (const r of rows) {
    sensors.add(r.sensor_source);
    if (r.signal_class === 'DRONE' && r.identifier) drones.add(r.identifier);
  }
  return {
    summary: {
      total_records_found: rows.length,
      unique_drones_detected: drones.size,
      sensor_coverage_count: sensors.size,
    },
    data: rows,
  };
}

/** Sanitize RSSI exactly like the backend: only [-128, 0] counts. */
function saneRssi(v: number | null | undefined): number | null {
  return typeof v === 'number' && v >= -128 && v <= 0 ? v : null;
}

function haversineM(lat1: number, lng1: number, lat2: number, lng2: number): number {
  const R = 6371000;
  const toRad = (d: number) => (d * Math.PI) / 180;
  const dLat = toRad(lat2 - lat1);
  const dLng = toRad(lng2 - lng1);
  const a =
    Math.sin(dLat / 2) ** 2 +
    Math.cos(toRad(lat1)) * Math.cos(toRad(lat2)) * Math.sin(dLng / 2) ** 2;
  return 2 * R * Math.asin(Math.min(1, Math.sqrt(a)));
}

/** Port of query.py:_estimate_location (log-distance path loss + movement allowance). */
function estimateLocation(
  estLat: number | null,
  estLng: number | null,
  rssiMax: number | null,
  strong: { lat: number; lng: number } | null,
  spanM: number,
  timeBuckets: number
): EstimatedLocation | null {
  if (estLat == null || estLng == null) return null;
  let closestM = rssiMax != null ? 10 ** ((-59 - rssiMax) / (10 * 2.5)) : 30.0;
  closestM = Math.max(3.0, Math.min(closestM, 300.0));
  const mobile = spanM > 150 && timeBuckets >= 3;
  const strongPass = rssiMax != null && rssiMax > -60;
  let radius = strongPass ? closestM + 15.0 : closestM + spanM * (mobile ? 0.5 : 0.25);
  radius = Math.max(8.0, Math.min(radius, 1000.0));
  const out: EstimatedLocation = {
    lat: estLat,
    lng: estLng,
    radius_m: Math.round(radius * 10) / 10,
    closest_approach_m: Math.round(closestM * 10) / 10,
    method: 'rssi_weighted_centroid',
    mobile,
  };
  if (strong) out.closest_approach = strong;
  return out;
}

export function snapshotEntities(snap: JedSnapshot, q: SnapshotQuery): EntitiesResult {
  const rows = filterRecords(snap, q).slice(0, BASE_CAP);

  interface Acc {
    signal_class: string;
    identifier: string | null;
    count: number;
    firstMs: number;
    lastMs: number;
    rssiMin: number | null;
    rssiMax: number | null;
    rssiLast: number | null;
    entityName: string | null;
    buckets: Set<number>;
    locs: Set<string>;
    sumLat: number;
    sumLng: number;
    last: SignalRecord;
    seenBy: Set<string>;
    wSum: number;
    wLat: number;
    wLng: number;
    strongRssi: number;
    strong: { lat: number; lng: number } | null;
    minLat: number;
    maxLat: number;
    minLng: number;
    maxLng: number;
    lastDrone: SignalRecord | null;
  }

  const groups = new Map<string, Acc>();
  // rows are DESC; the first record seen per group is its most recent one.
  for (const r of rows) {
    const key = `${r.signal_class}|${r.identifier ?? ''}`;
    const ts = Date.parse(r.timestamp);
    const { lat, lng } = r.sensor_coordinates;
    const rssi = saneRssi(r.signal_strength_rssi);
    let g = groups.get(key);
    if (!g) {
      g = {
        signal_class: r.signal_class,
        identifier: r.identifier,
        count: 0,
        firstMs: ts,
        lastMs: ts,
        rssiMin: null,
        rssiMax: null,
        rssiLast: rssi,
        entityName: null,
        buckets: new Set(),
        locs: new Set(),
        sumLat: 0,
        sumLng: 0,
        last: r,
        seenBy: new Set(),
        wSum: 0,
        wLat: 0,
        wLng: 0,
        strongRssi: -Infinity,
        strong: null,
        minLat: lat,
        maxLat: lat,
        minLng: lng,
        maxLng: lng,
        lastDrone: null,
      };
      groups.set(key, g);
    }
    g.count += 1;
    g.firstMs = Math.min(g.firstMs, ts);
    if (rssi != null) {
      g.rssiMin = g.rssiMin == null ? rssi : Math.min(g.rssiMin, rssi);
      g.rssiMax = g.rssiMax == null ? rssi : Math.max(g.rssiMax, rssi);
      if (g.rssiLast == null) g.rssiLast = rssi; // first non-null in DESC order
    }
    if (g.entityName == null && r.entity_name) g.entityName = r.entity_name;
    if (r.seen_by) g.seenBy.add(r.seen_by);
    g.buckets.add(Math.floor(ts / 1000 / 300));
    g.locs.add(`${lat.toFixed(4)},${lng.toFixed(4)}`);
    g.sumLat += lat;
    g.sumLng += lng;
    const w = 10 ** ((rssi ?? -100) / 10);
    g.wSum += w;
    g.wLat += w * lat;
    g.wLng += w * lng;
    const effRssi = rssi ?? -Infinity;
    if (g.strong == null || effRssi > g.strongRssi) {
      g.strongRssi = effRssi;
      g.strong = { lat, lng };
    }
    g.minLat = Math.min(g.minLat, lat);
    g.maxLat = Math.max(g.maxLat, lat);
    g.minLng = Math.min(g.minLng, lng);
    g.maxLng = Math.max(g.maxLng, lng);
    if (g.lastDrone == null && r.signal_class === 'DRONE' && r.payload_details) g.lastDrone = r;
  }

  const entities: Entity[] = [];
  for (const g of groups.values()) {
    const spanM = haversineM(g.minLat, g.minLng, g.maxLat, g.maxLng);
    const timeBuckets = g.buckets.size;
    const distinctLocations = g.locs.size;
    const meta = snap.enrichment[`${g.signal_class}|${g.identifier ?? ''}`] ?? {};

    const ent: Entity = {
      identifier: g.identifier,
      signal_class: g.signal_class,
      entity_name: g.entityName,
      detection_count: g.count,
      first_seen: new Date(g.firstMs).toISOString(),
      last_seen: new Date(g.lastMs).toISOString(),
      rssi_min: g.rssiMin,
      rssi_max: g.rssiMax,
      rssi_last: g.rssiLast,
      time_buckets: timeBuckets,
      distinct_locations: distinctLocations,
      span_m: Math.round(spanM * 10) / 10,
      centroid: { lat: g.sumLat / g.count, lng: g.sumLng / g.count },
      last_location: { ...g.last.sensor_coordinates },
      persistent: timeBuckets >= 3 && distinctLocations >= 3 && spanM >= 40,
      seen_by: [...g.seenBy],
      vendor: meta.vendor ?? null,
      category:
        meta.category ??
        ({ WIFI: 'wifi', CELL: 'cell', CAMERA: 'camera', DRONE: 'drone' } as Record<string, string>)[
          g.signal_class
        ] ??
        null,
      model: meta.model ?? null,
      details: meta.details ?? {},
      estimated_location: estimateLocation(
        g.wSum > 0 ? g.wLat / g.wSum : null,
        g.wSum > 0 ? g.wLng / g.wSum : null,
        g.rssiMax,
        g.strong,
        spanM,
        timeBuckets
      ),
    };

    const d = g.lastDrone?.payload_details;
    if (g.signal_class === 'DRONE' && d) {
      ent.ua_type = d.ua_type;
      ent.model = ent.model ?? d.ua_type;
      ent.altitude_m = d.drone_altitude_m;
      ent.height_m = d.drone_height_m ?? null;
      ent.height_agl = d.drone_height_agl ?? null;
      ent.drone_location = { lat: d.drone_lat, lng: d.drone_lng };
      if (d.pilot_lat != null && d.pilot_lng != null) {
        ent.pilot_location = { lat: d.pilot_lat, lng: d.pilot_lng };
      }
      ent.estimated_location = {
        lat: d.drone_lat,
        lng: d.drone_lng,
        radius_m: 0.0,
        closest_approach_m: 0.0,
        method: 'broadcast_remote_id',
        mobile: true,
      };
    }
    entities.push(ent);
  }

  entities.sort((a, b) => b.detection_count - a.detection_count);
  const limited = entities.slice(0, q.limit ?? 2000);

  const sensors = new Set(rows.map((r) => r.sensor_source));
  return {
    summary: {
      total_entities: groups.size,
      total_detections: rows.length,
      sensor_coverage_count: sensors.size,
    },
    entities: limited,
  };
}
