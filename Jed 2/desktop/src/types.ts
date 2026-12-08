// TypeScript types mirroring the Heimdall query API contract
// (contract/openapi.yaml -> SpatialTemporalResult).

export type SignalClass = 'DRONE' | 'WIFI' | 'BLE' | 'CELL' | 'CAMERA';

/** UI-level filter: the four signal classes plus an "all" pseudo-filter. */
export type FilterType = SignalClass | 'ALL';

export interface SensorCoordinates {
  lat: number;
  lng: number;
}

/**
 * payload_details on a DRONE record. Keys match exactly what the backend emits
 * (drone_* / pilot_* prefixes), see openapi.yaml + live response.
 */
export interface DronePayload {
  drone_lat: number;
  drone_lng: number;
  drone_altitude_m: number | null;
  drone_height_m?: number | null;
  drone_height_agl?: boolean | null;
  pilot_lat: number | null;
  pilot_lng: number | null;
  speed_mps: number | null;
  heading_deg: number | null;
  ua_type: string | null;
  signal_strength_rssi: number | null;
}

export interface SignalRecord {
  timestamp: string; // ISO 8601
  sensor_source: string;
  sensor_coordinates: SensorCoordinates;
  /** DRONE | WIFI | BLE | CELL — typed as string to be forward-compatible. */
  signal_class: SignalClass | string;
  identifier: string | null;
  entity_name: string | null;
  signal_strength_rssi: number | null;
  /** Which user account's phone captured this detection (null for legacy rows). */
  seen_by?: string | null;
  /** Present only on DRONE rows. */
  payload_details?: DronePayload | null;
}

export interface QuerySummary {
  total_records_found: number;
  unique_drones_detected: number;
  sensor_coverage_count: number;
}

export interface SpatialTemporalResult {
  summary: QuerySummary;
  data: SignalRecord[];
}

export interface Sensor {
  sensor_id: string;
  device_model: string | null;
  label: string | null;
  last_seen: string | null;
}

export interface LatLng {
  lat: number;
  lng: number;
}

/**
 * A distinct DEVICE, aggregated from many raw detections by /query/entities.
 * This is what the UI shows — one entity, one marker, one row — instead of a
 * dot per detection.
 */
export interface Entity {
  /** Display identifier. For drones this is the HASHED Remote ID (see ridHash.ts). */
  identifier: string | null;
  /** Backend lookup key for drill-down (raw for legacy rows) — never displayed or exported. */
  query_id?: string | null;
  signal_class: SignalClass | string;
  entity_name: string | null;
  detection_count: number;
  first_seen: string;
  last_seen: string;
  rssi_min: number | null;
  rssi_max: number | null;
  rssi_last: number | null;
  /** Distinct 5-min windows the device appeared in (persistence over time). */
  time_buckets: number;
  /** Distinct phone positions it was seen from (persistence over space). */
  distinct_locations: number;
  /** Spatial spread of where it was seen, meters. */
  span_m: number;
  centroid: LatLng;
  last_location: LatLng;
  /** Follower heuristic: reappears across time AND space. */
  persistent: boolean;
  /** User account(s) whose phones captured this device (empty for legacy rows). */
  seen_by?: string[];
  /** Manufacturer decoded from the raw advertisement (BLE) / OUI / carrier. */
  vendor?: string | null;
  /**
   * Fine-grained device category resolved locally from the advertisement:
   * audio | phone | tablet | computer | watch | wearable | tag | sensor |
   * appliance | tv | health | vehicle | hid | beacon | camera | lighting |
   * ble_generic | wifi | cell | drone.
   */
  category?: string | null;
  /** Concrete model / device string when one could be resolved. */
  model?: string | null;
  /** Free-form decoded details (company id, services, sensor readings, …). */
  details?: Record<string, unknown> | null;
  ua_type?: string | null;
  /** Drone broadcast MSL altitude in meters (height above sea level). */
  altitude_m?: number | null;
  /** Drone-broadcast height above ground/takeoff (the "how high off the ground" number). */
  height_m?: number | null;
  height_agl?: boolean | null;
  drone_location?: LatLng;
  /** Operator / ground-controller location a drone broadcasts, when present. */
  pilot_location?: LatLng | null;
  /** RSSI-weighted position estimate + uncertainty (see backend triangulation). */
  estimated_location?: EstimatedLocation | null;
}

/** RSSI-weighted best-guess of where a device actually is (see backend triangulation). */
export interface EstimatedLocation {
  lat: number;
  lng: number;
  radius_m: number;
  closest_approach_m: number;
  method: string;
  mobile: boolean;
  closest_approach?: LatLng;
}

export interface EntitiesSummary {
  total_entities: number;
  total_detections: number;
  sensor_coverage_count: number;
}

export interface EntitiesResult {
  summary: EntitiesSummary;
  entities: Entity[];
}

/** Type guard: does this record carry a usable drone payload? */
export function isDroneRecord(
  r: SignalRecord
): r is SignalRecord & { payload_details: DronePayload } {
  const p = r.payload_details;
  return (
    r.signal_class === 'DRONE' &&
    !!p &&
    typeof p.drone_lat === 'number' &&
    typeof p.drone_lng === 'number'
  );
}
