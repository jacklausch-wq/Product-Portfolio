// Shared color system for the control-room UI. Kept in one place so the map,
// grid and chrome stay coherent.

export const SIGNAL_COLORS: Record<string, string> = {
  DRONE: '#ff2d55', // high-contrast red — reserved for drones
  WIFI: '#22d3ee', // cyan
  BLE: '#a78bfa', // violet
  CELL: '#f5761c', // amber-orange
  CAMERA: '#eab308', // gold — surveillance cameras
};

export const PILOT_COLOR = '#ffb300'; // amber — ground controller / pilot
export const SENSOR_TRAIL_COLOR = '#5eead4'; // mint — phone breadcrumb trail
export const DRONE_PATH_COLOR = SIGNAL_COLORS.DRONE;

export function signalColor(cls: string): string {
  return SIGNAL_COLORS[cls] ?? '#8aa0b2';
}
