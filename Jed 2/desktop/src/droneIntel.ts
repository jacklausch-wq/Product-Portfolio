// Drone identity + heading intelligence decoded from Remote ID broadcasts.
// Mirror of the Android app's DroneIntel.kt — keep the two in sync.
//
// A CTA-2063-A serial is [4-char manufacturer code][1 hex length char][serial tail].
// The manufacturer code identifies the maker; model is vendor-opaque and NOT part of
// the standard, so we only claim what's verifiable. Do not add model tables without
// a verified source.

export const MFR_CODES: Record<string, string> = {
  '1581': 'DJI',
};

/** Manufacturer from a CTA-2063-A serial, or null when unknown. */
export function manufacturer(serial: string | null | undefined): string | null {
  if (!serial || serial.length < 5) return null;
  return MFR_CODES[serial.slice(0, 4)] ?? null;
}

/** "DJI Helicopter/Multirotor" — honest make + airframe class. */
export function makeLine(serial: string | null | undefined, uaType: string | null | undefined): string {
  const make = manufacturer(serial);
  const cls = uaType && uaType !== 'None' ? uaType : 'Unknown airframe';
  return make ? `${make} ${cls}` : cls;
}

const COMPASS_8 = ['N', 'NE', 'E', 'SE', 'S', 'SW', 'W', 'NW'];

export function compass(bearing: number): string {
  return COMPASS_8[Math.floor(((bearing + 22.5) % 360) / 45)];
}

/**
 * ODID "Direction" is track over ground (direction of travel), 0..359; 361 = unknown.
 * Remote ID does not broadcast camera/gimbal yaw — track is the best available proxy
 * for where the aircraft is pointed (multirotors generally fly nose-forward).
 */
export function validHeading(headingDeg: number | null | undefined): number | null {
  return headingDeg != null && headingDeg >= 0 && headingDeg <= 359.9 ? headingDeg : null;
}

/** "moving S (187°)" / "hovering, last track S (187°)" / null when not broadcast. */
export function headingLine(
  headingDeg: number | null | undefined,
  speedMps: number | null | undefined
): string | null {
  const h = validHeading(headingDeg);
  if (h == null) return null;
  const speed = speedMps ?? 0;
  return speed < 0.3
    ? `hovering, last track ${compass(h)} (${Math.round(h)}°)`
    : `moving ${compass(h)} (${Math.round(h)}°)`;
}

/** Project a point distM meters along a bearing (flat-earth approx — fine at map scale). */
export function destPoint(
  lat: number,
  lng: number,
  bearingDeg: number,
  distM: number
): { lat: number; lng: number } {
  const rad = (bearingDeg * Math.PI) / 180;
  return {
    lat: lat + (distM * Math.cos(rad)) / 111_320,
    lng: lng + (distM * Math.sin(rad)) / (111_320 * Math.cos((lat * Math.PI) / 180)),
  };
}
