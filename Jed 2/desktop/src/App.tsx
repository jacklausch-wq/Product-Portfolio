import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import TopBar from './components/TopBar';
import TrackingMap from './components/TrackingMap';
import DetectionList from './components/DetectionList';
import DataStudio from './components/DataStudio';
import TimeScrubber from './components/TimeScrubber';
import LoginScreen from './components/LoginScreen';
import UsersPanel from './components/UsersPanel';
import ChangePassword from './components/ChangePassword';
import DroneSearch, { entityMatches } from './components/DroneSearch';
import PhoneUploadBadge from './components/PhoneUploadBadge';

import { getApiBase, queryEntities, querySpatialTemporal, setApiBase, AuthError } from './api';
import { getCreds, setCreds, type Creds } from './auth';
import { getSnapshot } from './snapshot';
import type { Entity, EntitiesResult, FilterType, SignalRecord } from './types';
import { DAY_MS, utcDayStart } from './utils';

// Default to the current UTC day so freshly-uploaded sensor data is visible on first load.
// A baked snapshot instead opens on its most interesting day — the newest DRONE record's
// day (falling back to the newest record of any type) — so the export never starts empty.
const TODAY_START = utcDayStart(Date.now());

function initialDayStart(): number {
  const snap = getSnapshot();
  if (!snap || snap.records.length === 0) return TODAY_START;
  let newestAny = -Infinity;
  let newestDrone = -Infinity;
  for (const r of snap.records) {
    const ts = Date.parse(r.timestamp);
    if (Number.isNaN(ts)) continue;
    if (ts > newestAny) newestAny = ts;
    if (r.signal_class === 'DRONE' && ts > newestDrone) newestDrone = ts;
  }
  const anchor = newestDrone > -Infinity ? newestDrone : newestAny;
  return anchor > -Infinity ? utcDayStart(anchor) : TODAY_START;
}

const INITIAL_DAY_START = initialDayStart();
// Open on the whole drone history so every drone is searchable immediately; one click on a
// day preset in the scrubber narrows it down.
const ALL_TIME_START = Date.UTC(2020, 0, 1);
const allTimeRange = (): [number, number] => [ALL_TIME_START, Date.now() + 3_600_000];

const entityKey = (e: Entity) => `${e.signal_class}:${e.query_id ?? e.identifier ?? ''}`;

export default function App() {
  const [apiBase, setApiBaseState] = useState<string>(() => getApiBase());
  // Auth: a baked snapshot needs no login (data is embedded); live mode gates on creds.
  const snapshotMode = !!getSnapshot();
  const [creds, setCredsState] = useState<Creds | null>(() => getCreds());
  const [showUsers, setShowUsers] = useState(false);
  const [showPassword, setShowPassword] = useState(false);
  // Prompt a password change once, right after logging in with the starter password.
  const [nudgePassword, setNudgePassword] = useState(false);
  const [dayStart, setDayStart] = useState<number>(INITIAL_DAY_START);
  const [range, setRange] = useState<[number, number]>(allTimeRange);
  const [filterType, setFilterType] = useState<FilterType>('DRONE');
  const [followersOnly, setFollowersOnly] = useState(false);
  // Free-text search: filters the drone finder, the map and the device table together.
  const [search, setSearch] = useState('');

  const [result, setResult] = useState<EntitiesResult | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // Selected device + its raw detection footprint (where the phone was each time it saw it).
  const [selected, setSelected] = useState<Entity | null>(null);
  const [footprint, setFootprint] = useState<SignalRecord[]>([]);

  // Layout state for the collapsible / resizable grid panel.
  const [gridCollapsed, setGridCollapsed] = useState(false);
  const [gridHeight, setGridHeight] = useState(240);

  // ---- Debounced entity query ----
  useEffect(() => {
    const controller = new AbortController();
    const timer = window.setTimeout(async () => {
      setLoading(true);
      setError(null);
      try {
        const r = await queryEntities(
          apiBase,
          {
            startTime: new Date(range[0]).toISOString(),
            endTime: new Date(range[1]).toISOString(),
            filterType,
            limit: 5000,
          },
          controller.signal
        );
        if (!controller.signal.aborted) {
          setResult(r);
          setLoading(false);
        }
      } catch (e) {
        if (!controller.signal.aborted) {
          if (e instanceof AuthError) {
            setCreds(null);
            setCredsState(null);
          }
          setError(e instanceof Error ? e.message : String(e));
          setLoading(false);
        }
      }
    }, 280);

    return () => {
      window.clearTimeout(timer);
      controller.abort();
    };
  }, [apiBase, range, filterType]);

  // ---- Fetch the selected device's raw detections (footprint + drill-down list) ----
  // Uses a WIDE window (full history), not the current scrubber window, so you can
  // click through EVERY detection of a device (e.g. every sighting of one drone).
  useEffect(() => {
    if (!selected || !selected.identifier) {
      setFootprint([]);
      return;
    }
    const controller = new AbortController();
    (async () => {
      try {
        const r = await querySpatialTemporal(
          apiBase,
          {
            startTime: new Date('2020-01-01T00:00:00Z').toISOString(),
            endTime: new Date(Date.now() + 86_400_000).toISOString(),
            // Drill-down by the backend key (raw for legacy rows); the UI only shows the hash.
            identifier: selected.query_id ?? selected.identifier ?? undefined,
            limit: 5000,
          },
          controller.signal
        );
        if (!controller.signal.aborted) setFootprint(r.data);
      } catch {
        /* footprint is best-effort */
      }
    })();
    return () => controller.abort();
  }, [selected, apiBase]);

  // No auto-refresh: the view stays put (zoom, area selection, drill-down) until
  // you explicitly hit the refresh button — which does a full page reload.

  const handleApiBaseChange = useCallback((v: string) => {
    setApiBase(v);
    setApiBaseState(getApiBase());
  }, []);

  const handleShiftDay = useCallback((delta: number) => {
    setDayStart((prev) => {
      const next = utcDayStart(prev + delta * DAY_MS);
      setRange([next, next + DAY_MS]);
      return next;
    });
  }, []);

  // ---- Grid panel resizer (drag the divider) ----
  const dragRef = useRef<{ startY: number; startH: number } | null>(null);
  const onDividerDown = useCallback(
    (e: React.MouseEvent) => {
      e.preventDefault();
      dragRef.current = { startY: e.clientY, startH: gridHeight };
      const onMove = (ev: MouseEvent) => {
        if (!dragRef.current) return;
        const delta = dragRef.current.startY - ev.clientY;
        const max = Math.max(200, window.innerHeight - 320);
        const next = Math.min(max, Math.max(140, dragRef.current.startH + delta));
        setGridHeight(next);
      };
      const onUp = () => {
        dragRef.current = null;
        window.removeEventListener('mousemove', onMove);
        window.removeEventListener('mouseup', onUp);
      };
      window.addEventListener('mousemove', onMove);
      window.addEventListener('mouseup', onUp);
    },
    [gridHeight]
  );

  const allEntities = result?.entities ?? [];
  const followerCount = useMemo(
    () => allEntities.filter((e) => e.persistent).length,
    [allEntities]
  );
  const entities = useMemo(() => {
    let list = followersOnly ? allEntities.filter((e) => e.persistent) : allEntities;
    if (search.trim()) list = list.filter((e) => entityMatches(e, search));
    return list;
  }, [allEntities, followersOnly, search]);
  const drones = useMemo(() => entities.filter((e) => e.signal_class === 'DRONE'), [entities]);
  const allTime = range[0] < dayStart || range[1] > dayStart + DAY_MS;

  // Keep the selection valid when the underlying data changes.
  useEffect(() => {
    if (!selected) return;
    const k = entityKey(selected);
    const stillThere = allEntities.some((e) => entityKey(e) === k);
    if (!stillThere) setSelected(null);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [result]);

  const resizeSignal = gridCollapsed ? 0 : gridHeight;

  const handleLogout = useCallback(() => {
    setCreds(null);
    setCredsState(null);
    setResult(null);
    setSelected(null);
  }, []);

  // Live mode requires a login; a baked snapshot is self-contained and skips it.
  if (!snapshotMode && !creds) {
    return (
      <LoginScreen
        apiBase={apiBase}
        onApiBaseChange={handleApiBaseChange}
        onAuthed={(c) => {
          setCredsState(c);
        }}
      />
    );
  }

  return (
    <div className="app">
      <TopBar
        filterType={filterType}
        onFilterChange={setFilterType}
        summary={result?.summary ?? null}
        followerCount={followerCount}
        followersOnly={followersOnly}
        onToggleFollowers={() => setFollowersOnly((v) => !v)}
        loading={loading}
        error={error}
        apiBase={apiBase}
        onApiBaseChange={handleApiBaseChange}
        onRefresh={() => window.location.reload()}
        user={creds?.username ?? null}
        isAdmin={!!creds?.isAdmin}
        onManageUsers={() => setShowUsers(true)}
        onChangePassword={() => setShowPassword(true)}
        onLogout={handleLogout}
      />

      {showUsers && creds?.isAdmin && (
        <UsersPanel apiBase={apiBase} me={creds.username} onClose={() => setShowUsers(false)} />
      )}

      {(showPassword || nudgePassword) && creds && (
        <ChangePassword
          apiBase={apiBase}
          firstLogin={nudgePassword}
          onClose={() => {
            setShowPassword(false);
            setNudgePassword(false);
          }}
          onChanged={() => {
            setShowPassword(false);
            setNudgePassword(false);
          }}
        />
      )}

      <div className="workspace">
        <div className="map-pane">
          <TrackingMap
            entities={entities}
            selected={selected}
            onSelect={setSelected}
            footprint={footprint}
            resizeSignal={resizeSignal}
          />
          {(filterType === 'DRONE' || filterType === 'ALL') && (
            <DroneSearch
              drones={drones}
              query={search}
              onQueryChange={setSearch}
              selected={selected}
              onSelect={setSelected}
              allTime={allTime}
              onSearchAllTime={() => setRange(allTimeRange())}
              loading={loading}
            />
          )}
          {!snapshotMode && <PhoneUploadBadge apiBase={apiBase} healthy={!!result && !error} compact={!!selected} />}
          {/* Only the FIRST load blocks the map. Background auto-refreshes update
              silently (the TopBar shows a subtle SYNCING/ERROR badge instead). */}
          {loading && !result && (
            <div className="map-overlay">
              <span className="spinner" /> Loading…
            </div>
          )}
          {error && !result && (
            <div className="map-overlay error">
              <strong>Cannot reach backend</strong>
              <span>{error}</span>
              <span className="map-overlay-hint">
                Check the base URL in Settings (⚙) — currently <code>{apiBase}</code>
              </span>
            </div>
          )}
          {!loading && !error && result && entities.length === 0 && (
            <div className="map-overlay muted">
              {search.trim()
                ? `Nothing matches “${search.trim()}” in this window.`
                : filterType === 'DRONE'
                  ? 'No drones in this window. Try “All time” in the bottom-right, or another day.'
                  : 'No devices in this window. Try widening the time range or another day.'}
            </div>
          )}
          {selected && (
            <DetectionList
              entity={selected}
              records={footprint}
              onClose={() => setSelected(null)}
            />
          )}
        </div>

        {!gridCollapsed && (
          <div className="v-divider" onMouseDown={onDividerDown} title="Drag to resize" />
        )}

        <div className="grid-pane" style={{ height: gridCollapsed ? 40 : gridHeight }}>
          <DataStudio
            entities={entities}
            selected={selected}
            onSelect={setSelected}
            loading={loading}
            error={error}
            collapsed={gridCollapsed}
            onToggleCollapse={() => setGridCollapsed((v) => !v)}
          />
        </div>
      </div>

      <TimeScrubber
        dayStart={dayStart}
        range={range}
        onRangeChange={setRange}
        onShiftDay={handleShiftDay}
        loading={loading}
      />
    </div>
  );
}
