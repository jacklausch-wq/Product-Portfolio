import type {
  EntitiesResult,
  FilterType,
  Sensor,
  SpatialTemporalResult,
} from './types';
import { getSnapshot, snapshotEntities, snapshotSpatialTemporal } from './snapshot';
import { authHeader, type Creds, type WhoAmI } from './auth';
import { hashSerial } from './ridHash';

/** Thrown on a 401 so the UI can drop back to the login screen. */
export class AuthError extends Error {
  constructor() {
    super('Authentication failed');
    this.name = 'AuthError';
  }
}

const API_BASE_STORAGE_KEY = 'jed2.apiBase';
export const DEFAULT_API_BASE = 'http://localhost:8000';

/**
 * Resolve the active backend base URL. Precedence:
 *   1. runtime override saved in localStorage (in-app Settings)
 *   2. build-time VITE_API_BASE
 *   3. hard default (localhost:8000)
 */
export function getApiBase(): string {
  try {
    const stored = localStorage.getItem(API_BASE_STORAGE_KEY);
    if (stored && stored.trim()) return stored.trim();
  } catch {
    /* localStorage may be unavailable; fall through */
  }
  return (import.meta.env.VITE_API_BASE ?? DEFAULT_API_BASE).replace(/\/+$/, '');
}

export function setApiBase(value: string): void {
  const cleaned = value.trim().replace(/\/+$/, '');
  try {
    localStorage.setItem(API_BASE_STORAGE_KEY, cleaned);
  } catch {
    /* ignore persistence failures */
  }
}

export interface QueryParams {
  /** ISO 8601 inclusive lower bound. */
  startTime: string;
  /** ISO 8601 inclusive upper bound. */
  endTime: string;
  filterType?: FilterType;
  /** "min_lat,min_lng,max_lat,max_lng" */
  boundingBox?: string;
  /** Drill down to one device's raw detections (its MAC/BSSID/cell-id or serial). */
  identifier?: string;
  limit?: number;
}

function buildUrl(base: string, path: string): URL {
  // Ensure a well-formed absolute URL even if base lacks a scheme.
  const withScheme = /^https?:\/\//i.test(base) ? base : `http://${base}`;
  return new URL(path, withScheme.replace(/\/+$/, '') + '/');
}

/** Distinct DEVICES aggregated from raw detections — the primary view. */
export async function queryEntities(
  base: string,
  params: QueryParams,
  signal?: AbortSignal
): Promise<EntitiesResult> {
  const snap = getSnapshot();
  if (snap) return hashEntities(snapshotEntities(snap, params));
  const url = buildUrl(base, 'api/v1/query/entities');
  url.searchParams.set('start_time', params.startTime);
  url.searchParams.set('end_time', params.endTime);
  if (params.filterType && params.filterType !== 'ALL') {
    url.searchParams.set('filter_type', params.filterType);
  }
  if (params.boundingBox) url.searchParams.set('bounding_box', params.boundingBox);
  url.searchParams.set('limit', String(params.limit ?? 5000));

  const res = await fetch(url.toString(), {
    signal,
    headers: { Accept: 'application/json', ...authHeader() },
  });
  if (res.status === 401) throw new AuthError();
  if (!res.ok) throw new Error(`Entities query failed: ${res.status} ${res.statusText}`);
  return hashEntities((await res.json()) as EntitiesResult);
}

// ---- RID hashing: applied to every response before the UI sees it --------------------
// Drone identifiers come back raw for rows uploaded by older phones; the Jed 2 phone already
// uploads hashed IDs (hashing is idempotent, so both render identically).

async function hashEntities(r: EntitiesResult): Promise<EntitiesResult> {
  const entities = await Promise.all(
    r.entities.map(async (e) => {
      if (e.signal_class !== 'DRONE') return e;
      return {
        ...e,
        query_id: e.identifier,
        identifier: await hashSerial(e.identifier),
        entity_name: await hashSerial(e.entity_name),
      };
    })
  );
  return { ...r, entities };
}

async function hashRecords(r: SpatialTemporalResult): Promise<SpatialTemporalResult> {
  const data = await Promise.all(
    r.data.map(async (rec) =>
      rec.signal_class !== 'DRONE'
        ? rec
        : {
            ...rec,
            identifier: await hashSerial(rec.identifier),
            entity_name: await hashSerial(rec.entity_name),
          }
    )
  );
  return { ...r, data };
}

/** Raw detections — used to draw one device's footprint when it's selected. */
export async function querySpatialTemporal(
  base: string,
  params: QueryParams,
  signal?: AbortSignal
): Promise<SpatialTemporalResult> {
  const snap = getSnapshot();
  if (snap) return hashRecords(snapshotSpatialTemporal(snap, params));
  const url = buildUrl(base, 'api/v1/query/spatial-temporal');
  url.searchParams.set('start_time', params.startTime);
  url.searchParams.set('end_time', params.endTime);
  if (params.filterType && params.filterType !== 'ALL') {
    url.searchParams.set('filter_type', params.filterType);
  }
  if (params.boundingBox) url.searchParams.set('bounding_box', params.boundingBox);
  if (params.identifier) url.searchParams.set('identifier', params.identifier);
  url.searchParams.set('limit', String(params.limit ?? 500));

  const res = await fetch(url.toString(), {
    signal,
    headers: { Accept: 'application/json', ...authHeader() },
  });
  if (res.status === 401) throw new AuthError();
  if (!res.ok) {
    throw new Error(`Query failed: ${res.status} ${res.statusText}`);
  }
  return hashRecords((await res.json()) as SpatialTemporalResult);
}

export async function listSensors(
  base: string,
  signal?: AbortSignal
): Promise<Sensor[]> {
  const url = buildUrl(base, 'api/v1/sensors');
  const res = await fetch(url.toString(), {
    signal,
    headers: { Accept: 'application/json', ...authHeader() },
  });
  if (res.status === 401) throw new AuthError();
  if (!res.ok) throw new Error(`Sensors request failed: ${res.status}`);
  return (await res.json()) as Sensor[];
}

// ---- Auth + user management -------------------------------------------------

export interface ManagedUser {
  username: string;
  is_admin: boolean;
  created_at: string | null;
}

/** Verify credentials against /auth/me; returns the account or throws AuthError. */
export async function login(base: string, creds: Creds): Promise<WhoAmI> {
  const res = await fetch(buildUrl(base, 'api/v1/auth/me').toString(), {
    headers: { Accept: 'application/json', ...authHeader(creds) },
  });
  if (res.status === 401) throw new AuthError();
  if (!res.ok) throw new Error(`Login failed: ${res.status} ${res.statusText}`);
  return (await res.json()) as WhoAmI;
}

/** Change the signed-in user's own password (verifies the current one). */
export async function changeMyPassword(
  base: string,
  currentPassword: string,
  newPassword: string
): Promise<void> {
  const res = await fetch(buildUrl(base, 'api/v1/auth/password').toString(), {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', ...authHeader() },
    body: JSON.stringify({ current_password: currentPassword, new_password: newPassword }),
  });
  if (res.status === 401) throw new AuthError();
  if (!res.ok && res.status !== 204) {
    const detail = await res.json().catch(() => null);
    throw new Error(detail?.detail ?? `Change failed: ${res.status}`);
  }
}

export async function listUsers(base: string): Promise<ManagedUser[]> {
  const res = await fetch(buildUrl(base, 'api/v1/users').toString(), {
    headers: { Accept: 'application/json', ...authHeader() },
  });
  if (res.status === 401) throw new AuthError();
  if (!res.ok) throw new Error(`Could not list users: ${res.status}`);
  return (await res.json()) as ManagedUser[];
}

export async function createUser(
  base: string,
  username: string,
  password: string,
  isAdmin = false
): Promise<ManagedUser> {
  const res = await fetch(buildUrl(base, 'api/v1/users').toString(), {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', ...authHeader() },
    body: JSON.stringify({ username, password, is_admin: isAdmin }),
  });
  if (res.status === 401) throw new AuthError();
  if (!res.ok) {
    const detail = await res.json().catch(() => null);
    throw new Error(detail?.detail ?? `Create failed: ${res.status}`);
  }
  return (await res.json()) as ManagedUser;
}

export async function resetUserPassword(
  base: string,
  username: string,
  password: string
): Promise<void> {
  const res = await fetch(
    buildUrl(base, `api/v1/users/${encodeURIComponent(username)}/password`).toString(),
    {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', ...authHeader() },
      body: JSON.stringify({ password }),
    }
  );
  if (res.status === 401) throw new AuthError();
  if (!res.ok) {
    const detail = await res.json().catch(() => null);
    throw new Error(detail?.detail ?? `Reset failed: ${res.status}`);
  }
}

export async function deleteUser(base: string, username: string): Promise<void> {
  const res = await fetch(
    buildUrl(base, `api/v1/users/${encodeURIComponent(username)}`).toString(),
    { method: 'DELETE', headers: { ...authHeader() } }
  );
  if (res.status === 401) throw new AuthError();
  if (!res.ok && res.status !== 204) {
    const detail = await res.json().catch(() => null);
    throw new Error(detail?.detail ?? `Delete failed: ${res.status}`);
  }
}
