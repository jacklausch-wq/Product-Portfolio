import { useEffect, useMemo, useRef, useState } from 'react';
import type { Entity } from '../types';
import { makeLine } from '../droneIntel';
import { isoToMs, relativeTime } from '../utils';
import { DRONE_PATH_COLOR } from '../theme';

// Left-hand drone finder: one searchable, sortable list of every drone in the current time
// window. Type to filter (ID / make / who saw it), Enter or click to jump to a drone.

type SortKey = 'recent' | 'seen' | 'make';

interface DroneSearchProps {
  drones: Entity[];
  query: string;
  onQueryChange: (q: string) => void;
  selected: Entity | null;
  onSelect: (e: Entity | null) => void;
  allTime: boolean;
  onSearchAllTime: () => void;
  loading: boolean;
}

export function entityMatches(e: Entity, q: string): boolean {
  const needle = q.trim().toLowerCase();
  if (!needle) return true;
  const hay = [
    e.identifier,
    e.entity_name,
    e.vendor,
    e.model,
    e.signal_class === 'DRONE' ? makeLine(e.identifier, e.ua_type) : e.category,
    ...(e.seen_by ?? []),
  ]
    .filter(Boolean)
    .join(' ')
    .toLowerCase();
  return needle.split(/\s+/).every((t) => hay.includes(t));
}

const keyOf = (e: Entity) => `${e.signal_class}:${e.query_id ?? e.identifier ?? ''}`;

export default function DroneSearch({
  drones,
  query,
  onQueryChange,
  selected,
  onSelect,
  allTime,
  onSearchAllTime,
  loading,
}: DroneSearchProps) {
  const [sort, setSort] = useState<SortKey>('recent');
  const [collapsed, setCollapsed] = useState(false);
  const inputRef = useRef<HTMLInputElement>(null);

  // "/" or Cmd/Ctrl+F focuses the search box from anywhere.
  useEffect(() => {
    const onKey = (ev: KeyboardEvent) => {
      const typing = (ev.target as HTMLElement)?.tagName === 'INPUT';
      if ((ev.key === '/' && !typing) || ((ev.metaKey || ev.ctrlKey) && ev.key.toLowerCase() === 'f')) {
        ev.preventDefault();
        setCollapsed(false);
        window.setTimeout(() => inputRef.current?.focus(), 0);
      }
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, []);

  const list = useMemo(() => {
    const out = [...drones];
    if (sort === 'recent') out.sort((a, b) => isoToMs(b.last_seen) - isoToMs(a.last_seen));
    else if (sort === 'seen') out.sort((a, b) => b.detection_count - a.detection_count);
    else out.sort((a, b) => makeLine(a.identifier, a.ua_type).localeCompare(makeLine(b.identifier, b.ua_type)));
    return out;
  }, [drones, sort]);

  const selKey = selected ? keyOf(selected) : null;
  const pilots = drones.filter((d) => d.pilot_location).length;

  if (collapsed) {
    return (
      <button className="drone-search-pill" onClick={() => setCollapsed(false)} title="Open drone finder ( / )">
        🔍 Drones · {drones.length}
      </button>
    );
  }

  return (
    <aside className="drone-search">
      <div className="ds-head">
        <span className="ds-title" style={{ color: DRONE_PATH_COLOR }}>
          DRONES
        </span>
        <span className="ds-count">
          {drones.length}
          {pilots > 0 ? ` · ${pilots} w/ pilot location` : ''}
        </span>
        <button className="sel-clear" onClick={() => setCollapsed(true)} title="Minimize">
          –
        </button>
      </div>

      <div className="ds-search">
        <input
          ref={inputRef}
          value={query}
          placeholder="Search ID, make, or who saw it…   ( / )"
          spellCheck={false}
          onChange={(e) => onQueryChange(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === 'Enter' && list.length > 0) onSelect(list[0]);
            if (e.key === 'Escape') onQueryChange('');
          }}
        />
        {query && (
          <button className="ds-clear" onClick={() => onQueryChange('')} title="Clear search">
            ✕
          </button>
        )}
      </div>

      <div className="ds-sort" role="group" aria-label="Sort drones">
        {(
          [
            ['recent', 'Latest'],
            ['seen', 'Most seen'],
            ['make', 'Make'],
          ] as [SortKey, string][]
        ).map(([k, label]) => (
          <button key={k} className={sort === k ? 'active' : ''} onClick={() => setSort(k)}>
            {label}
          </button>
        ))}
      </div>

      <div className="ds-list">
        {list.length === 0 && !loading && (
          <div className="ds-empty">
            {query ? <>No drones match “{query}” in this time window.</> : <>No drones in this time window.</>}
            {!allTime && (
              <button className="ds-wide" onClick={onSearchAllTime}>
                Search all time
              </button>
            )}
          </div>
        )}
        {list.map((d) => {
          const k = keyOf(d);
          const isSel = k === selKey;
          return (
            <button
              key={k}
              className={`ds-row${isSel ? ' selected' : ''}`}
              onClick={() => onSelect(isSel ? null : d)}
            >
              <div className="ds-row-top">
                <span className="ds-make">{makeLine(d.identifier, d.ua_type)}</span>
                <span className="ds-ago">{relativeTime(d.last_seen)}</span>
              </div>
              <div className="ds-id">{d.identifier ?? 'unknown ID'}</div>
              <div className="ds-meta">
                {d.detection_count.toLocaleString()}× seen
                {d.height_m != null && <> · {Math.round(d.height_m)} m up</>}
                {d.pilot_location && <> · pilot located</>}
                {d.seen_by && d.seen_by.length > 0 && <> · by {d.seen_by.join(', ')}</>}
              </div>
            </button>
          );
        })}
      </div>
    </aside>
  );
}
