import { useEffect, useMemo, useState } from 'react';
import {
  MapContainer,
  TileLayer,
  Polyline,
  CircleMarker,
  Circle,
  Marker,
  Popup,
  Tooltip,
  useMap,
} from 'react-leaflet';
import type { LatLngExpression } from 'leaflet';
import L from 'leaflet';
import type { Entity, SignalRecord } from '../types';
import {
  DRONE_PATH_COLOR,
  PILOT_COLOR,
  SENSOR_TRAIL_COLOR,
  signalColor,
} from '../theme';
import MarkerClusterGroup from 'react-leaflet-cluster';
import { droneIcon, pilotIcon, typeIcon, typeGlyphHtml } from './mapIcons';
import { destPoint, headingLine, makeLine, validHeading } from '../droneIntel';
import {
  fmtUtc,
  fmtUtcTime,
  fmtCoord,
  isoToMs,
  plainName,
  approxDistanceLabel,
  haversineM,
  fmtDistance,
  relativeTime,
} from '../utils';

// Neutral start view (continental US); the map fits to your data as soon as it loads.
const DEFAULT_CENTER: LatLngExpression = [39.5, -98.35];
const DEFAULT_ZOOM = 4;
const FOLLOWER_COLOR = '#ff2d55';
const PATH_COLOR = '#ff8c42'; // explicit "path of travel" for a moving device

interface TrackingMapProps {
  entities: Entity[];
  selected: Entity | null;
  onSelect: (e: Entity | null) => void;
  /** Raw detections for the selected device — where the phone was each time. */
  footprint: SignalRecord[];
  resizeSignal: number;
}

/** Type-badge marker diameter (px), scaled by detection count (log). */
function markerSizeFor(count: number): number {
  return Math.round(20 + Math.min(20, Math.log2(count + 1) * 2.4));
}

/** Category glyphs shown in the map legend. */
const LEGEND_CATEGORIES: [string, string][] = [
  ['phone', 'Phone'],
  ['audio', 'Audio'],
  ['watch', 'Watch'],
  ['wearable', 'Wearable'],
  ['tag', 'Tag/Tracker'],
  ['sensor', 'Sensor'],
  ['health', 'Health'],
  ['computer', 'Computer'],
  ['tv', 'TV/Media'],
  ['appliance', 'Appliance'],
  ['hid', 'HID'],
  ['beacon', 'Beacon'],
  ['ble_generic', 'BLE (other)'],
];

// Built once: a new divIcon per render makes react-leaflet swap the marker DOM on every update.
const DRONE_ICON = droneIcon();
const PILOT_ICON = pilotIcon();

function entityPos(e: Entity): [number, number] | null {
  const p = e.last_location ?? e.centroid;
  if (!p || typeof p.lat !== 'number' || typeof p.lng !== 'number') return null;
  return [p.lat, p.lng];
}

function entityKey(e: Entity): string {
  return `${e.signal_class}:${e.query_id ?? e.identifier ?? 'unknown'}`;
}

/** Invalidate Leaflet's cached size when the container is resized by the layout. */
function MapResizer({ signal }: { signal: number }) {
  const map = useMap();
  useEffect(() => {
    const id = window.setTimeout(() => map.invalidateSize({ animate: false }), 60);
    return () => window.clearTimeout(id);
  }, [signal, map]);
  return null;
}

/** Fit to the current point set, on data change and manual request. */
function FitBounds({ points, fitToken }: { points: [number, number][]; fitToken: number }) {
  const map = useMap();
  const boundsKey = useMemo(
    () => points.map((p) => `${p[0].toFixed(5)},${p[1].toFixed(5)}`).sort().join('|'),
    [points]
  );
  useEffect(() => {
    if (points.length === 0) return;
    const bounds = L.latLngBounds(points as LatLngExpression[]);
    if (!bounds.isValid()) return;
    map.fitBounds(bounds.pad(0.2), { maxZoom: 17, animate: false });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [boundsKey, fitToken]);
  return null;
}

export default function TrackingMap({
  entities,
  selected,
  onSelect,
  footprint,
  resizeSignal,
}: TrackingMapProps) {
  const [fitToken, setFitToken] = useState(0);
  const [satellite, setSatellite] = useState(false);
  const [legendOpen, setLegendOpen] = useState(false);

  const nonDrone = useMemo(
    () => entities.filter((e) => e.signal_class !== 'DRONE'),
    [entities]
  );
  const drones = useMemo(
    () => entities.filter((e) => e.signal_class === 'DRONE'),
    [entities]
  );

  // Footprint = where the phone was, chronologically, for the selected device.
  const footprintPath = useMemo(() => {
    return footprint
      .map((r) => ({
        pos: [r.sensor_coordinates.lat, r.sensor_coordinates.lng] as [number, number],
        ts: isoToMs(r.timestamp),
        rssi: r.signal_strength_rssi,
      }))
      .filter((p) => typeof p.pos[0] === 'number' && typeof p.pos[1] === 'number')
      .sort((a, b) => a.ts - b.ts);
  }, [footprint]);

  // What the viewport fits to: the selection's footprint when present, else all devices.
  // Drones contribute their own broadcast position + operator, so they stay in view.
  const fitPoints = useMemo(() => {
    const dronePts = (e: Entity): [number, number][] =>
      [e.drone_location, e.pilot_location]
        .filter((p): p is { lat: number; lng: number } => !!p)
        .map((p) => [p.lat, p.lng]);
    if (footprintPath.length > 0) {
      const pts = footprintPath.map((p) => p.pos);
      if (selected?.signal_class === 'DRONE') pts.push(...dronePts(selected));
      return pts;
    }
    const pts: [number, number][] = [];
    for (const e of entities) {
      const p = e.signal_class === 'DRONE' && e.drone_location ? null : entityPos(e);
      if (p) pts.push(p);
      if (e.signal_class === 'DRONE') pts.push(...dronePts(e));
    }
    return pts;
  }, [entities, footprintPath, selected]);

  const selectedKey = selected ? entityKey(selected) : null;
  // A selected device flagged "mobile" → render its detections as an explicit path of travel.
  const isMobileSel = selected?.estimated_location?.mobile === true && footprintPath.length > 1;

  return (
    <div className="map-root">
      <MapContainer
        center={DEFAULT_CENTER}
        zoom={DEFAULT_ZOOM}
        className="leaflet-map"
        preferCanvas
        zoomControl
        worldCopyJump
      >
        {satellite ? (
          <TileLayer
            key="sat"
            attribution="Imagery &copy; Esri, Maxar, Earthstar Geographics, and the GIS community"
            url="https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}"
            maxZoom={20}
          />
        ) : (
          // CARTO dark_matter now requires an API key; Esri Dark Gray Canvas is keyless.
          <>
            <TileLayer
              key="dark"
              attribution="Tiles &copy; Esri &mdash; Esri, HERE, Garmin, &copy; OpenStreetMap contributors"
              url="https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Dark_Gray_Base/MapServer/tile/{z}/{y}/{x}"
              maxNativeZoom={16}
              maxZoom={20}
            />
            <TileLayer
              key="dark-labels"
              url="https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Dark_Gray_Reference/MapServer/tile/{z}/{y}/{x}"
              maxNativeZoom={16}
              maxZoom={20}
            />
          </>
        )}

        <MapResizer signal={resizeSignal} />
        <FitBounds points={fitPoints} fitToken={fitToken} />

        {/* Selected device: RSSI-triangulated best estimate + uncertainty ring */}
        {selected?.estimated_location && (
          <>
            <Circle
              center={[selected.estimated_location.lat, selected.estimated_location.lng]}
              radius={selected.estimated_location.radius_m}
              pathOptions={{
                color: '#ffd166',
                weight: 1.5,
                fillColor: '#ffd166',
                fillOpacity: 0.1,
              }}
            />
            <CircleMarker
              center={[selected.estimated_location.lat, selected.estimated_location.lng]}
              radius={5}
              pathOptions={{ color: '#0a0e14', weight: 1.5, fillColor: '#ffd166', fillOpacity: 1 }}
            >
              <Tooltip direction="top">
                Best estimate · ±{Math.round(selected.estimated_location.radius_m)} m
                {selected.estimated_location.mobile ? ' · on the move' : ''}
              </Tooltip>
            </CircleMarker>
          </>
        )}

        {/* Selected device: sensed-from footprint (static) OR an explicit PATH OF TRAVEL (mobile) */}
        {footprintPath.length > 0 && (
          <>
            {footprintPath.length > 1 && (
              <Polyline
                positions={footprintPath.map((p) => p.pos)}
                pathOptions={
                  isMobileSel
                    ? { color: PATH_COLOR, weight: 4, opacity: 0.95 }
                    : { color: SENSOR_TRAIL_COLOR, weight: 3, opacity: 0.9, dashArray: '2 6' }
                }
              />
            )}
            {footprintPath.map((p, i) => (
              <CircleMarker
                key={`fp-${i}`}
                center={p.pos}
                radius={3.5}
                pathOptions={{
                  color: '#0a0e14',
                  weight: 1,
                  fillColor: isMobileSel ? PATH_COLOR : SENSOR_TRAIL_COLOR,
                  fillOpacity: 0.95,
                }}
              >
                <Tooltip direction="top" offset={[0, -3]}>
                  {isMobileSel ? 'Track point' : 'Sensed from here'} · {fmtUtc(p.ts)}
                  {p.rssi != null ? ` · ${p.rssi} dBm` : ''}
                </Tooltip>
              </CircleMarker>
            ))}
            {isMobileSel && (
              <>
                <CircleMarker
                  center={footprintPath[0].pos}
                  radius={7}
                  pathOptions={{ color: '#0a0e14', weight: 2, fillColor: '#26b549', fillOpacity: 1 }}
                >
                  <Tooltip permanent direction="right" offset={[6, 0]}>
                    ▶ start · {fmtUtcTime(footprintPath[0].ts)}
                  </Tooltip>
                </CircleMarker>
                <CircleMarker
                  center={footprintPath[footprintPath.length - 1].pos}
                  radius={7}
                  pathOptions={{ color: '#0a0e14', weight: 2, fillColor: PATH_COLOR, fillOpacity: 1 }}
                >
                  <Tooltip permanent direction="right" offset={[6, 0]}>
                    ● latest · {fmtUtcTime(footprintPath[footprintPath.length - 1].ts)}
                  </Tooltip>
                </CircleMarker>
              </>
            )}
          </>
        )}

        {/* One category-badge marker per non-drone device (clustered so 1000+ icons don't hang the tab) */}
        <MarkerClusterGroup
          chunkedLoading
          maxClusterRadius={50}
          showCoverageOnHover={false}
          disableClusteringAtZoom={19}
        >
        {nonDrone.map((e) => {
          const pos = entityPos(e);
          if (!pos) return null;
          const key = entityKey(e);
          const isSel = key === selectedKey;
          const color = signalColor(e.signal_class);
          const cat = e.category ?? e.signal_class;
          return (
            <Marker
              key={key}
              position={pos}
              icon={typeIcon(cat, {
                size: markerSizeFor(e.detection_count),
                persistent: e.persistent,
                selected: isSel,
              })}
              zIndexOffset={isSel ? 800 : e.persistent ? 400 : 0}
              eventHandlers={{ click: () => onSelect(isSel ? null : e) }}
            >
              <Tooltip direction="top">
                <strong style={{ color }}>{plainName(e)}</strong>
                <br />
                {approxDistanceLabel(e.rssi_last)} away · seen {relativeTime(e.last_seen)} ·{' '}
                {e.detection_count.toLocaleString()}×
                {e.persistent ? ' · ⚠ follows you' : ''}
              </Tooltip>
              <Popup>
                <EntityPopup e={e} />
              </Popup>
            </Marker>
          );
        })}
        </MarkerClusterGroup>

        {/* Selection highlight ring (white dashed) */}
        {selected &&
          selected.signal_class !== 'DRONE' &&
          (() => {
            const pos = entityPos(selected);
            return pos ? (
              <CircleMarker
                center={pos}
                radius={markerSizeFor(selected.detection_count) / 2 + 6}
                pathOptions={{ color: '#ffffff', weight: 2, fill: false, dashArray: '3 4' }}
              />
            ) : null;
          })()}

        {/* Drone devices + operator/pilot location */}
        {drones.map((e) => {
          const p = e.drone_location ?? e.last_location;
          if (!p) return null;
          const pilot = e.pilot_location;
          const isSelDrone = entityKey(e) === selectedKey;
          return (
            <div key={entityKey(e)}>
              {isSelDrone && (
                <CircleMarker
                  center={[p.lat, p.lng]}
                  radius={22}
                  pathOptions={{ color: '#ffffff', weight: 2, fill: false, dashArray: '3 4' }}
                />
              )}
              {/* Tether: drone → operator */}
              {pilot && (
                <Polyline
                  positions={[
                    [p.lat, p.lng],
                    [pilot.lat, pilot.lng],
                  ]}
                  pathOptions={{ color: PILOT_COLOR, weight: 1.5, opacity: 0.8, dashArray: '3 5' }}
                />
              )}
              <Marker
                position={[p.lat, p.lng]}
                icon={DRONE_ICON}
                zIndexOffset={isSelDrone ? 1200 : 1000}
                eventHandlers={{ click: () => onSelect(isSelDrone ? null : e) }}
              >
                <Tooltip direction="top" offset={[0, -14]}>
                  <strong style={{ color: DRONE_PATH_COLOR }}>
                    {makeLine(e.identifier, e.ua_type).toUpperCase()}
                  </strong>{' '}
                  {e.identifier ?? ''}
                </Tooltip>
              </Marker>
              {pilot && (
                <Marker
                  position={[pilot.lat, pilot.lng]}
                  icon={PILOT_ICON}
                  zIndexOffset={900}
                  eventHandlers={{ click: () => onSelect(e) }}
                >
                  <Tooltip direction="top" offset={[0, -12]}>
                    <strong style={{ color: PILOT_COLOR }}>OPERATOR</strong>
                  </Tooltip>
                </Marker>
              )}
            </div>
          );
        })}

        {/* Selected drone: track ray — what ground lies in the direction it's heading.
            Remote ID broadcasts course over ground (not camera yaw); a moving multirotor
            generally flies nose-forward, so this is the best available "pointing" proxy. */}
        {selected?.signal_class === 'DRONE' &&
          (() => {
            const rec = [...footprint]
              .sort((a, b) => isoToMs(b.timestamp) - isoToMs(a.timestamp))
              .find((r) => r.payload_details && validHeading(r.payload_details.heading_deg) != null);
            const p = rec?.payload_details;
            if (!p) return null;
            const h = validHeading(p.heading_deg)!;
            const end = destPoint(p.drone_lat, p.drone_lng, h, 400);
            return (
              <Polyline
                positions={[
                  [p.drone_lat, p.drone_lng],
                  [end.lat, end.lng],
                ]}
                pathOptions={{ color: DRONE_PATH_COLOR, weight: 3, opacity: 0.9, dashArray: '8 6' }}
              >
                <Tooltip sticky>
                  {headingLine(p.heading_deg, p.speed_mps)} — ray shows what lies that way
                </Tooltip>
              </Polyline>
            );
          })()}
      </MapContainer>

      {/* Selected device banner */}
      {selected && (
        <div className={`map-selected${isMobileSel ? ' moving' : ''}`}>
          <span
            className="sel-dot"
            style={{ background: isMobileSel ? PATH_COLOR : signalColor(selected.signal_class) }}
          />
          <span className="sel-name">{plainName(selected)}</span>
          <span className="sel-meta">
            {isMobileSel ? (
              <strong style={{ color: PATH_COLOR }}>
                ↝ ON THE MOVE — showing path of travel ({footprintPath.length} points, start → latest)
              </strong>
            ) : (
              <>
                {selected.detection_count.toLocaleString()} detections ·{' '}
                {selected.distinct_locations} locations
                {selected.persistent ? ' · ⚠ persistent' : ''}
              </>
            )}
          </span>
          <button className="sel-clear" onClick={() => onSelect(null)} title="Clear selection">
            ✕
          </button>
        </div>
      )}

      {!legendOpen ? (
        <button className="map-legend-pill" onClick={() => setLegendOpen(true)} title="Show legend">
          Legend
        </button>
      ) : (
      <div className="map-legend">
        <div className="legend-title">
          LEGEND · marker size = detections
          <button className="legend-close" onClick={() => setLegendOpen(false)} title="Hide legend">
            ✕
          </button>
        </div>
        <LegendRow color={DRONE_PATH_COLOR} label="Drone (click to select)" shape="diamond" />
        <LegendRow color={PILOT_COLOR} label="Drone operator / pilot" shape="dot" />
        <LegendRow color={FOLLOWER_COLOR} label="Persistent (possible follower)" shape="ring" />
        <LegendRow color={SENSOR_TRAIL_COLOR} label="Phone footprint (selected)" shape="line" />
        <LegendRow color={PATH_COLOR} label="Path of travel (moving device)" shape="line" />
        <LegendRow color={signalColor('WIFI')} label="Wi-Fi" shape="dot" />
        <LegendRow color={signalColor('CELL')} label="Cell" shape="dot" />
        <div className="legend-title legend-sub">BLE device categories</div>
        <div className="legend-glyphs">
          {LEGEND_CATEGORIES.map(([cat, label]) => (
            <LegendGlyph key={cat} category={cat} label={label} />
          ))}
        </div>
      </div>
      )}

      <button
        className="map-fit-btn"
        onClick={() => setFitToken((t) => t + 1)}
        title="Fit map to current data"
      >
        Fit to data
      </button>
      <button
        className="map-fit-btn"
        style={{ top: 52 }}
        onClick={() => setSatellite((s) => !s)}
        title="Toggle satellite / dark basemap"
      >
        {satellite ? '🗺 Map' : '🛰 Satellite'}
      </button>
    </div>
  );
}

function Row({ k, v }: { k: string; v: string }) {
  return (
    <div className="hd-popup-row">
      <span className="hd-popup-k">{k}</span>
      <span className="hd-popup-v">{v}</span>
    </div>
  );
}

/** Render one decoded `details` value compactly (arrays -> comma list). */
function formatDetail(v: unknown): string {
  if (Array.isArray(v)) return v.join(', ');
  if (typeof v === 'boolean') return v ? 'yes' : 'no';
  return String(v);
}

export function EntityPopup({ e }: { e: Entity }) {
  const color = signalColor(e.signal_class);
  const cat = e.category ?? e.signal_class ?? 'device';
  const detailEntries = Object.entries(e.details ?? {}).filter(
    ([, v]) => v !== null && v !== undefined && v !== ''
  );
  return (
    <div className="hd-popup">
      <div className="hd-popup-title" style={{ color }}>
        <span
          className="hd-popup-glyph"
          dangerouslySetInnerHTML={{ __html: typeGlyphHtml(cat, 14, color) }}
        />
        {String(cat).toUpperCase()} ·{' '}
        {e.model ??
          e.entity_name ??
          (e.signal_class === 'DRONE' ? makeLine(e.identifier, e.ua_type) : 'unnamed device')}
      </div>
      {e.vendor && <Row k="Vendor" v={e.vendor} />}
      <Row k="Category" v={String(cat)} />
      {e.model && <Row k="Model" v={e.model} />}
      {e.entity_name && <Row k="Name" v={e.entity_name} />}
      <Row k={e.signal_class === 'DRONE' ? 'Remote ID (hashed)' : 'Identifier'} v={e.identifier ?? '—'} />
      <Row k="Detections" v={e.detection_count.toLocaleString()} />
      {e.signal_class === 'DRONE' && e.drone_location ? (
        <>
          <Row k="Make / class" v={makeLine(e.identifier, e.ua_type)} />
          {e.altitude_m != null && <Row k="Altitude (MSL)" v={`${Math.round(e.altitude_m)} m`} />}
          {e.height_m != null && (
            <Row
              k={e.height_agl ? 'Height (AGL)' : 'Height (above takeoff)'}
              v={`${Math.round(e.height_m)} m off the ground`}
            />
          )}
          <Row
            k="Distance from you"
            v={`~${fmtDistance(haversineM(e.last_location, e.drone_location))} (drone’s own GPS)`}
          />
          <Row k="Drone at" v={fmtCoord(e.drone_location.lat, e.drone_location.lng)} />
          {e.pilot_location && (
            <Row k="Operator at" v={fmtCoord(e.pilot_location.lat, e.pilot_location.lng)} />
          )}
          {e.seen_by && e.seen_by.length > 0 && (
            <Row k="Seen by" v={e.seen_by.join(', ')} />
          )}
        </>
      ) : (
        <Row k="Approx. distance" v={`${approxDistanceLabel(e.rssi_last)} away`} />
      )}
      <Row
        k="RSSI (last / max)"
        v={`${e.rssi_last ?? '—'} / ${e.rssi_max ?? '—'} dBm`}
      />
      <Row k="First seen" v={fmtUtc(isoToMs(e.first_seen))} />
      <Row k="Last seen" v={fmtUtc(isoToMs(e.last_seen))} />
      <Row k="Distinct locations" v={String(e.distinct_locations)} />
      <Row k="Time windows" v={String(e.time_buckets)} />
      <Row k="Spatial span" v={`${Math.round(e.span_m)} m`} />
      <Row k="Last seen at" v={fmtCoord(e.last_location.lat, e.last_location.lng)} />
      {e.estimated_location && (
        <>
          <Row
            k="Est. location"
            v={fmtCoord(e.estimated_location.lat, e.estimated_location.lng)}
          />
          <Row
            k="Est. uncertainty"
            v={`±${Math.round(e.estimated_location.radius_m)} m${
              e.estimated_location.mobile ? ' · on the move' : ''
            }`}
          />
        </>
      )}
      {detailEntries.length > 0 && (
        <div className="hd-popup-details">
          {detailEntries.map(([k, v]) => (
            <Row key={k} k={k} v={formatDetail(v)} />
          ))}
        </div>
      )}
      {e.persistent && (
        <div className="hd-popup-flag" style={{ color: FOLLOWER_COLOR }}>
          ⚠ Persistent — reappears across time &amp; space
        </div>
      )}
    </div>
  );
}

function LegendRow({
  color,
  label,
  shape,
}: {
  color: string;
  label: string;
  shape: 'dot' | 'diamond' | 'ring' | 'line';
}) {
  return (
    <div className="legend-row">
      <span
        className={`legend-swatch legend-${shape}`}
        style={{ '--c': color } as React.CSSProperties}
      />
      <span>{label}</span>
    </div>
  );
}

function LegendGlyph({ category, label }: { category: string; label: string }) {
  return (
    <span className="legend-glyph" title={label}>
      <span
        className="legend-glyph-svg"
        dangerouslySetInnerHTML={{ __html: typeGlyphHtml(category, 14) }}
      />
      {label}
    </span>
  );
}
