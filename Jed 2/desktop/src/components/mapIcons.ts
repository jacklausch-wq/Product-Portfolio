import L from 'leaflet';
import { PILOT_COLOR, signalColor } from '../theme';

/**
 * Fine-grained device glyphs (inner SVG markup only — wrapped in <svg> by the
 * helpers below). Keyed by our decoded CATEGORY taxonomy (see backend
 * decode.py) plus the four raw SIGNAL classes (WIFI/BLE/CELL/DRONE).
 *
 * Every glyph is a single-fill silhouette (holes via fill-rule="evenodd") so it
 * recolors cleanly on a class-colored disc.
 */
const BT_RUNE =
  '<path d="M14.24 12l3.32-3.32c.25-.25.25-.66 0-.91L12.7 2.91a.64.64 0 00-1.09.45v6.28L7.35 5.38a.64.64 0 10-.9.9L10.83 12l-4.38 4.38a.64.64 0 10.9.9l4.26-4.26v6.28c0 .57.69.86 1.09.45l4.86-4.86c.25-.25.25-.66 0-.91L14.24 12zm-.61-6.9l2.02 2.02-2.02 2.02V5.1zm0 13.8v-4.04l2.02 2.02-2.02 2.02z"/>';

export const TYPE_GLYPHS: Record<string, string> = {
  // ---- Raw signal classes ------------------------------------------------ //
  WIFI:
    '<path d="M12 20a1.75 1.75 0 110-3.5 1.75 1.75 0 010 3.5z"/>' +
    '<path d="M4.6 9.5a10.5 10.5 0 0114.8 0l-2.1 2.1a7.5 7.5 0 00-10.6 0L4.6 9.5z"/>' +
    '<path d="M8 12.9a5.7 5.7 0 018 0l-2.1 2.1a2.7 2.7 0 00-3.8 0L8 12.9z"/>',
  BLE: BT_RUNE,
  CELL:
    '<rect x="2" y="14" width="3.4" height="7" rx="1"/>' +
    '<rect x="7.1" y="10" width="3.4" height="11" rx="1"/>' +
    '<rect x="12.2" y="6" width="3.4" height="15" rx="1"/>' +
    '<rect x="17.3" y="2" width="3.4" height="19" rx="1"/>',
  DRONE:
    '<circle cx="5.5" cy="5.5" r="2.8"/><circle cx="18.5" cy="5.5" r="2.8"/>' +
    '<circle cx="5.5" cy="18.5" r="2.8"/><circle cx="18.5" cy="18.5" r="2.8"/>' +
    '<rect x="8.5" y="8.5" width="7" height="7" rx="2"/>' +
    '<rect x="6.6" y="6.9" width="10.8" height="2.2" rx="1.1" transform="rotate(45 12 12)"/>' +
    '<rect x="6.6" y="14.9" width="10.8" height="2.2" rx="1.1" transform="rotate(-45 12 12)"/>',

  // ---- Decoded categories ------------------------------------------------ //
  audio:
    '<path d="M12 4a7 7 0 00-7 7v3.5H4V11a8 8 0 0116 0v3.5h-1V11a7 7 0 00-7-7z"/>' +
    '<rect x="3.4" y="13.6" width="3.4" height="6.8" rx="1.5"/>' +
    '<rect x="17.2" y="13.6" width="3.4" height="6.8" rx="1.5"/>',
  phone:
    '<path fill-rule="evenodd" d="M8 2h8a2 2 0 012 2v16a2 2 0 01-2 2H8a2 2 0 01-2-2V4a2 2 0 012-2zm0 3.2v11.6h8V5.2H8z"/>' +
    '<rect x="10.4" y="18.4" width="3.2" height="1.6" rx="0.8"/>',
  tablet:
    '<path fill-rule="evenodd" d="M6 3h12a2 2 0 012 2v14a2 2 0 01-2 2H6a2 2 0 01-2-2V5a2 2 0 012-2zm0.5 3v12h11V6h-11z"/>',
  computer:
    '<path fill-rule="evenodd" d="M6 5h12a1 1 0 011 1v9H5V6a1 1 0 011-1zm1 2v6h10V7H7z"/>' +
    '<path d="M2.8 16h18.4l-1.3 2.5a1 1 0 01-.9.5H5a1 1 0 01-.9-.5L2.8 16z"/>',
  watch:
    '<path fill-rule="evenodd" d="M8 8.5a2 2 0 012-2h4a2 2 0 012 2v7a2 2 0 01-2 2h-4a2 2 0 01-2-2v-7zm2 .5v6h4V9h-4z"/>' +
    '<path d="M9.6 6.4L10 3.4h4l.4 3z"/><path d="M9.6 17.6L10 20.6h4l.4-3z"/>',
  wearable:
    '<path fill-rule="evenodd" d="M12 3a3 3 0 013 3v12a3 3 0 01-6 0V6a3 3 0 013-3zm0 6a2 2 0 100 4 2 2 0 000-4z"/>',
  tag:
    '<path fill-rule="evenodd" d="M12 3.5a8.5 8.5 0 100 17 8.5 8.5 0 000-17zm0 2.5a6 6 0 110 12 6 6 0 010-12z"/>' +
    '<circle cx="12" cy="12" r="2.4"/>' +
    '<rect x="11.2" y="0.6" width="1.6" height="4"/><rect x="11.2" y="19.4" width="1.6" height="4"/>' +
    '<rect x="0.6" y="11.2" width="4" height="1.6"/><rect x="19.4" y="11.2" width="4" height="1.6"/>',
  sensor:
    '<path fill-rule="evenodd" d="M12 2a3 3 0 013 3v7.3a5 5 0 11-6 0V5a3 3 0 013-3zm0 2a1 1 0 00-1 1v8.5l-.5.4a3 3 0 103 0l-.5-.4V5a1 1 0 00-1-1z"/>' +
    '<circle cx="12" cy="17" r="2.2"/>',
  appliance:
    '<path fill-rule="evenodd" d="M6 2h12a1 1 0 011 1v18a1 1 0 01-1 1H6a1 1 0 01-1-1V3a1 1 0 011-1zm1 2v6h10V4H7zm0 8v8h10v-8H7z"/>' +
    '<rect x="8" y="5" width="1.5" height="3" rx="0.5"/><rect x="8" y="13" width="1.5" height="4" rx="0.5"/>',
  tv:
    '<path fill-rule="evenodd" d="M3 5h18a1 1 0 011 1v10a1 1 0 01-1 1H3a1 1 0 01-1-1V6a1 1 0 011-1zm1 2v8h16V7H4z"/>' +
    '<rect x="8.5" y="18.8" width="7" height="1.8" rx="0.9"/>',
  health:
    '<path fill-rule="evenodd" d="M12 21S3 14.6 3 8.9A4.8 4.8 0 0112 6a4.8 4.8 0 019 2.9C21 14.6 12 21 12 21zM11 10H9v2h2v2h2v-2h2v-2h-2V8h-2v2z"/>',
  vehicle:
    '<path fill-rule="evenodd" d="M5 10l1.4-3.6A2 2 0 018.3 5h7.4a2 2 0 011.9 1.4L19 10a2 2 0 012 2v3a1 1 0 01-1 1h-1.2a2.3 2.3 0 01-4.6 0H9.8a2.3 2.3 0 01-4.6 0H4a1 1 0 01-1-1v-3a2 2 0 012-2zm2.6-.6h8.8l-.9-2.2a1 1 0 00-.9-.6H9.4a1 1 0 00-.9.6l-1 2.2z"/>' +
    '<circle cx="7.5" cy="16" r="1.6"/><circle cx="16.5" cy="16" r="1.6"/>',
  hid:
    '<path fill-rule="evenodd" d="M2.6 7h18.8a1 1 0 011 1v8a1 1 0 01-1 1H2.6a1 1 0 01-1-1V8a1 1 0 011-1zM4 9.2v1.6h1.8V9.2H4zm3 0v1.6h1.8V9.2H7zm3 0v1.6h1.8V9.2H10zm3 0v1.6h1.8V9.2H13zm3 0v1.6h1.8V9.2H16zm3 0v1.6h.9V9.2h-.9zM4 12v1.6h1.8V12H4zm3 0v1.6h9V12H7zm10.2 0v1.6H19V12h-1.8z"/>',
  beacon:
    '<circle cx="12" cy="12" r="2.4"/>' +
    '<path fill-rule="evenodd" d="M7.8 7.8a6 6 0 000 8.4l1.4-1.4a4 4 0 010-5.6L7.8 7.8zm8.4 0l-1.4 1.4a4 4 0 010 5.6l1.4 1.4a6 6 0 000-8.4zM5 5a9.5 9.5 0 000 14l1.4-1.4a7.5 7.5 0 010-11.2L5 5zm14 0l-1.4 1.4a7.5 7.5 0 010 11.2L19 19A9.5 9.5 0 0019 5z"/>',
  camera:
    '<path fill-rule="evenodd" d="M9 4l1.2-1.6A1 1 0 0111 2h2a1 1 0 01.8.4L15 4h4a2 2 0 012 2v11a2 2 0 01-2 2H5a2 2 0 01-2-2V6a2 2 0 012-2h4zm3 4a4.5 4.5 0 100 9 4.5 4.5 0 000-9zm0 2a2.5 2.5 0 110 5 2.5 2.5 0 010-5z"/>',
  lighting:
    '<path fill-rule="evenodd" d="M12 2a7 7 0 00-4 12.7V17a1 1 0 001 1h6a1 1 0 001-1v-2.3A7 7 0 0012 2zm0 2a5 5 0 013 9l-.4.3V16h-5.2v-1.7L9 13a5 5 0 013-9z"/>' +
    '<rect x="9.4" y="19" width="5.2" height="1.6" rx="0.8"/><rect x="10.2" y="21.2" width="3.6" height="1.4" rx="0.7"/>',
  ble_generic: BT_RUNE,

  DEFAULT: '<circle cx="12" cy="12" r="6"/>',
};

/** Map a category / signal class to its owning signal class (for coloring). */
function classFor(key: string): string {
  const k = String(key ?? '').toLowerCase();
  if (k === 'wifi') return 'WIFI';
  if (k === 'cell') return 'CELL';
  if (k === 'drone') return 'DRONE';
  if (k === 'camera') return 'CAMERA';
  const up = String(key ?? '').toUpperCase();
  if (up === 'WIFI' || up === 'CELL' || up === 'DRONE' || up === 'CAMERA') return up;
  // Everything else (audio/phone/watch/tag/… and BLE itself) is a BLE sub-type.
  return 'BLE';
}

/** Resolve inner glyph markup for a category/class, with sane fallbacks. */
function glyphFor(key: string): string {
  if (key && TYPE_GLYPHS[key]) return TYPE_GLYPHS[key];
  const up = String(key ?? '').toUpperCase();
  if (TYPE_GLYPHS[up]) return TYPE_GLYPHS[up]; // WIFI/BLE/CELL/DRONE fallback
  return TYPE_GLYPHS.ble_generic ?? TYPE_GLYPHS.DEFAULT;
}

/** Inline SVG string for a category/class glyph — used in the table and legend. */
export function typeGlyphHtml(category: string, size = 16, color?: string): string {
  const fill = color ?? signalColor(classFor(category));
  const inner = glyphFor(category);
  return `<svg viewBox="0 0 24 24" width="${size}" height="${size}" fill="${fill}" fill-rule="evenodd" style="vertical-align:middle">${inner}</svg>`;
}

/**
 * A circular type-badge map marker: the category glyph on a class-colored disc,
 * sized by detection count, with a red ring when persistent (follower) or a
 * white ring when selected.
 */
export function typeIcon(
  category: string,
  opts: { size?: number; persistent?: boolean; selected?: boolean } = {}
): L.DivIcon {
  const color = signalColor(classFor(category));
  const s = Math.round(opts.size ?? 26);
  const ring = opts.selected ? '#ffffff' : opts.persistent ? '#ff2d55' : 'rgba(10,14,20,0.85)';
  const rw = opts.selected || opts.persistent ? 2.5 : 1;
  const inner = glyphFor(category);
  const g = Math.round(s * 0.58);
  const glyph = `<svg viewBox="0 0 24 24" width="${g}" height="${g}" fill="#0a0e14" fill-rule="evenodd">${inner}</svg>`;
  return L.divIcon({
    className: 'hd-marker',
    html: `<span class="hd-type" style="--c:${color};--ring:${ring};--rw:${rw}px;width:${s}px;height:${s}px">${glyph}</span>`,
    iconSize: [s, s],
    iconAnchor: [s / 2, s / 2],
    popupAnchor: [0, -s / 2],
  });
}

/**
 * Small colored dot for ordinary Wi-Fi / BLE / Cell devices. Uses a Leaflet
 * divIcon (pure CSS) so there are no image assets to 404.
 */
export function deviceIcon(signalClass: string): L.DivIcon {
  const color = signalColor(signalClass);
  return L.divIcon({
    className: 'hd-marker',
    html: `<span class="hd-dot" style="--dot:${color}"></span>`,
    iconSize: [18, 18],
    iconAnchor: [9, 9],
    popupAnchor: [0, -9],
  });
}

/** High-contrast red drone marker (diamond core + pulsing ring). */
export function droneIcon(): L.DivIcon {
  return L.divIcon({
    className: 'hd-marker',
    html: `<span class="hd-drone"><span class="hd-drone-ring"></span><span class="hd-drone-core"></span></span>`,
    iconSize: [30, 30],
    iconAnchor: [15, 15],
    popupAnchor: [0, -16],
  });
}

/** Amber pilot / ground-controller marker. */
export function pilotIcon(): L.DivIcon {
  return L.divIcon({
    className: 'hd-marker',
    html: `<span class="hd-pilot" style="--pilot:${PILOT_COLOR}">P</span>`,
    iconSize: [24, 24],
    iconAnchor: [12, 12],
    popupAnchor: [0, -12],
  });
}
