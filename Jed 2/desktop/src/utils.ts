// Small formatting / download helpers.

// The API stores/returns UTC; the analyst wants local Eastern time. The 'sv-SE'
// locale renders as ISO-style "YYYY-MM-DD HH:MM", and timeZone does the ET (DST-aware) shift.
const ET = 'America/New_York';

/** Format an epoch-ms as "YYYY-MM-DD HH:MM ET" (Eastern, DST-aware). */
export function fmtUtc(ms: number): string {
  if (Number.isNaN(ms)) return '—';
  return (
    new Date(ms).toLocaleString('sv-SE', {
      timeZone: ET,
      year: 'numeric',
      month: '2-digit',
      day: '2-digit',
      hour: '2-digit',
      minute: '2-digit',
      hour12: false,
    }) + ' ET'
  );
}

/** Format just the time-of-day in Eastern (HH:MM). */
export function fmtUtcTime(ms: number): string {
  if (Number.isNaN(ms)) return '—';
  return new Date(ms).toLocaleString('sv-SE', {
    timeZone: ET,
    hour: '2-digit',
    minute: '2-digit',
    hour12: false,
  });
}

/** Parse an ISO timestamp to epoch-ms, tolerant of null. */
export function isoToMs(iso: string | null | undefined): number {
  if (!iso) return NaN;
  return new Date(iso).getTime();
}

export const HOUR_MS = 3_600_000;
export const DAY_MS = 86_400_000;

/** UTC midnight (epoch-ms) for the day containing `ms`. */
export function utcDayStart(ms: number): number {
  const d = new Date(ms);
  return Date.UTC(d.getUTCFullYear(), d.getUTCMonth(), d.getUTCDate());
}

/** Format a coordinate pair compactly. */
export function fmtCoord(lat?: number | null, lng?: number | null): string {
  if (lat == null || lng == null) return '—';
  return `${lat.toFixed(5)}, ${lng.toFixed(5)}`;
}

// ---- Plain-language helpers (for non-technical viewers) ----

/** Turn a decoded category slug into everyday words. */
export function friendlyCategory(cat?: string | null): string {
  switch ((cat ?? '').toLowerCase()) {
    case 'audio': return 'earbuds / speaker';
    case 'phone': return 'phone';
    case 'tablet': return 'tablet';
    case 'computer': return 'computer';
    case 'watch': return 'watch';
    case 'wearable': return 'wearable';
    case 'tag': return 'tracker tag';
    case 'sensor': return 'sensor';
    case 'appliance': return 'appliance';
    case 'tv': return 'TV / media';
    case 'health': return 'health device';
    case 'vehicle': return 'vehicle';
    case 'hid': return 'keyboard / mouse';
    case 'beacon': return 'beacon';
    case 'camera': return 'camera';
    case 'lighting': return 'smart light';
    case 'wifi': return 'Wi-Fi network';
    case 'cell': return 'cell tower';
    case 'drone': return 'drone';
    case 'ble_generic':
    case '': return 'Bluetooth device';
    default: return cat ?? 'device';
  }
}

/** Human-friendly device label, front-and-center for non-technical viewers. */
export function plainName(e: {
  model?: string | null;
  vendor?: string | null;
  category?: string | null;
  entity_name?: string | null;
  signal_class: string;
}): string {
  if (e.model) return e.model;
  const cat = friendlyCategory(e.category ?? e.signal_class);
  if (e.vendor) return `${e.vendor} ${cat}`;
  if (e.entity_name) return e.entity_name;
  return cat;
}

/** RSSI (dBm) → proximity word. */
export function proximityWord(rssi?: number | null): string {
  if (rssi == null) return 'unknown';
  if (rssi > -55) return 'very close';
  if (rssi > -75) return 'near';
  return 'far';
}

/** RSSI (dBm) → rough distance in meters via log-distance path loss
 *  (TxRef ~ -59 dBm @ 1 m, n ~ 2.5). Very approximate — multipath/TX-power vary. */
export function approxDistanceM(rssi?: number | null): number | null {
  if (rssi == null) return null;
  const d = Math.pow(10, (-59 - rssi) / (10 * 2.5));
  return Math.max(1, Math.min(200, d));
}

/** "~4 m" / "~23 m" label from RSSI. */
export function approxDistanceLabel(rssi?: number | null): string {
  const d = approxDistanceM(rssi);
  if (d == null) return '—';
  return d < 10 ? `~${d.toFixed(1)} m` : `~${Math.round(d)} m`;
}

/** "just now" / "3 min ago" / "2 h ago" from an ISO timestamp. */
export function relativeTime(iso: string | null | undefined): string {
  const ms = isoToMs(iso);
  if (Number.isNaN(ms)) return '—';
  const secs = Math.max(0, (Date.now() - ms) / 1000);
  if (secs < 45) return 'just now';
  if (secs < 3600) return `${Math.round(secs / 60)} min ago`;
  if (secs < 86400) return `${Math.round(secs / 3600)} h ago`;
  return `${Math.round(secs / 86400)} d ago`;
}

/** Great-circle distance between two lat/lng points, in meters. */
export function haversineM(
  a: { lat: number; lng: number },
  b: { lat: number; lng: number }
): number {
  const R = 6371000;
  const dLat = ((b.lat - a.lat) * Math.PI) / 180;
  const dLng = ((b.lng - a.lng) * Math.PI) / 180;
  const la1 = (a.lat * Math.PI) / 180;
  const la2 = (b.lat * Math.PI) / 180;
  const h =
    Math.sin(dLat / 2) ** 2 + Math.cos(la1) * Math.cos(la2) * Math.sin(dLng / 2) ** 2;
  return 2 * R * Math.asin(Math.sqrt(h));
}

/** "430 m" / "8.5 km" from a distance in meters. */
export function fmtDistance(m: number): string {
  return m < 1000 ? `${Math.round(m)} m` : `${(m / 1000).toFixed(1)} km`;
}

/** Trigger a client-side file download for arbitrary text content. */
export function downloadTextFile(
  filename: string,
  content: string,
  mime: string
): void {
  const blob = new Blob([content], { type: mime });
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  document.body.removeChild(a);
  URL.revokeObjectURL(url);
}
