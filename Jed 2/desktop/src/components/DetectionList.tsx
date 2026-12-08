import type { Entity, SignalRecord } from '../types';
import { plainName, fmtUtc, isoToMs, fmtCoord } from '../utils';
import { signalColor } from '../theme';
import { headingLine, makeLine } from '../droneIntel';
import { EntityPopup } from './TrackingMap';

interface DetectionListProps {
  entity: Entity;
  records: SignalRecord[];
  onClose: () => void;
}

/**
 * Drill-down: every individual detection of ONE selected device (full history),
 * newest first. For drones each row shows the broadcast altitude + drone/operator
 * coordinates; for everything else, where the phone was when it sensed it.
 */
export default function DetectionList({ entity, records, onClose }: DetectionListProps) {
  const isDrone = entity.signal_class === 'DRONE';
  const sorted = [...records].sort((a, b) => isoToMs(b.timestamp) - isoToMs(a.timestamp));

  return (
    <div className="detection-panel">
      <div className="detection-head">
        <span className="detection-title" style={{ color: signalColor(entity.signal_class) }}>
          {plainName(entity)}
        </span>
        <span className="detection-count">
          {isDrone && <>{makeLine(entity.identifier, entity.ua_type)} · </>}
          {sorted.length} detection{sorted.length === 1 ? '' : 's'}
        </span>
        <button className="sel-clear" onClick={onClose} title="Close">
          ✕
        </button>
      </div>
      <div className="detection-list">
        <div className="detection-summary">
          <EntityPopup e={entity} />
        </div>
        {sorted.length === 0 && <div className="detection-empty">Loading detections…</div>}
        {sorted.map((r, i) => {
          const p = r.payload_details;
          return (
            <div className="detection-row" key={`${r.timestamp}-${i}`}>
              <div className="detection-time">{fmtUtc(isoToMs(r.timestamp))}</div>
              <div className="detection-meta">
                {r.signal_strength_rssi != null && <span>{r.signal_strength_rssi} dBm</span>}
                {isDrone && p ? (
                  <>
                    <span>
                      alt {p.drone_altitude_m != null ? `${Math.round(p.drone_altitude_m)} m` : '—'}
                    </span>
                    {p.drone_height_m != null && (
                      <span>
                        {p.drone_height_agl ? 'AGL' : 'ht'} {Math.round(p.drone_height_m)} m
                      </span>
                    )}
                    {p.speed_mps != null && <span>{p.speed_mps.toFixed(1)} m/s</span>}
                    {headingLine(p.heading_deg, p.speed_mps) && (
                      <span>{headingLine(p.heading_deg, p.speed_mps)}</span>
                    )}
                    <span>drone {fmtCoord(p.drone_lat, p.drone_lng)}</span>
                    {p.pilot_lat != null && p.pilot_lng != null && (
                      <span>operator {fmtCoord(p.pilot_lat, p.pilot_lng)}</span>
                    )}
                  </>
                ) : (
                  <span>you: {fmtCoord(r.sensor_coordinates.lat, r.sensor_coordinates.lng)}</span>
                )}
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}
