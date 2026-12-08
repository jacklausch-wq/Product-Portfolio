import { useEffect, useState } from 'react';
import type { EntitiesSummary, FilterType } from '../types';
import { signalColor } from '../theme';
import { getSnapshot } from '../snapshot';

const FILTERS: FilterType[] = ['ALL', 'DRONE', 'WIFI', 'BLE', 'CELL', 'CAMERA'];

interface TopBarProps {
  filterType: FilterType;
  onFilterChange: (f: FilterType) => void;
  summary: EntitiesSummary | null;
  followerCount: number;
  followersOnly: boolean;
  onToggleFollowers: () => void;
  loading: boolean;
  error: string | null;
  apiBase: string;
  onApiBaseChange: (v: string) => void;
  onRefresh: () => void;
  user?: string | null;
  isAdmin?: boolean;
  onManageUsers?: () => void;
  onChangePassword?: () => void;
  onLogout?: () => void;
}

export default function TopBar({
  filterType,
  onFilterChange,
  summary,
  followerCount,
  followersOnly,
  onToggleFollowers,
  loading,
  error,
  apiBase,
  onApiBaseChange,
  onRefresh,
  user,
  isAdmin,
  onManageUsers,
  onChangePassword,
  onLogout,
}: TopBarProps) {
  const [settingsOpen, setSettingsOpen] = useState(false);
  const [draftBase, setDraftBase] = useState(apiBase);

  useEffect(() => setDraftBase(apiBase), [apiBase]);

  const isElectron = !!window.heimdall?.isElectron;
  const snapshot = getSnapshot();

  return (
    <header className="topbar">
      <div className="brand">
        <span className="brand-mark" aria-hidden />
        <div className="brand-text">
          <div className="brand-name">JED 2</div>
          <div className="brand-sub">
            Drone Tracking {isElectron ? '· Desktop' : '· Web'}
          </div>
        </div>
      </div>

      <div className="filters" role="group" aria-label="Signal type filter">
        {FILTERS.map((f) => {
          const active = f === filterType;
          const color = f === 'ALL' ? '#9fb2c4' : signalColor(f);
          return (
            <button
              key={f}
              className={`filter-chip${active ? ' active' : ''}`}
              style={active ? { borderColor: color, color } : undefined}
              onClick={() => onFilterChange(f)}
            >
              <span className="chip-dot" style={{ background: color }} />
              {f}
            </button>
          );
        })}
      </div>

      <div className="summary">
        <Stat label="Devices" value={summary?.total_entities} />
        <Stat label="Detections" value={summary?.total_detections} accent="#a78bfa" />
        <button
          type="button"
          className="stat"
          onClick={onToggleFollowers}
          title="Show only devices that persist across time & space (possible followers)"
          style={{
            background: followersOnly ? 'rgba(255,45,85,0.12)' : 'transparent',
            border: followersOnly ? '1px solid #ff2d55' : '1px solid transparent',
            borderRadius: 8,
            cursor: 'pointer',
            padding: '2px 10px',
          }}
        >
          <div className="stat-value" style={{ color: '#ff2d55' }}>
            {followerCount}
          </div>
          <div className="stat-label">Followers{followersOnly ? ' ✓' : ''}</div>
        </button>
      </div>

      <div className="topbar-status">
        {loading && <span className="status-badge loading">SYNCING…</span>}
        {!loading && error && (
          <span className="status-badge error" title={error}>
            API ERROR
          </span>
        )}
        {!loading && !error && (snapshot ? (
          <span
            className="status-badge loading"
            title={`Static export of ${snapshot.exported_at} — no live backend`}
          >
            SNAPSHOT
          </span>
        ) : (
          <span className="status-badge ok">LIVE</span>
        ))}
        <button className="icon-btn" onClick={onRefresh} title="Re-query now" aria-label="Refresh">
          ⟳
        </button>
        {isAdmin && onManageUsers && (
          <button
            className="icon-btn"
            onClick={onManageUsers}
            title="Manage users"
            aria-label="Manage users"
          >
            👥
          </button>
        )}
        <button
          className={`icon-btn${settingsOpen ? ' active' : ''}`}
          onClick={() => setSettingsOpen((v) => !v)}
          title="Backend settings"
          aria-label="Settings"
        >
          ⚙
        </button>
        {user && (
          <span className="topbar-user" title={isAdmin ? 'Signed in (admin)' : 'Signed in'}>
            {user}
            {isAdmin && <span className="topbar-user-badge">admin</span>}
          </span>
        )}
        {onChangePassword && (
          <button
            className="icon-btn"
            onClick={onChangePassword}
            title="Change password"
            aria-label="Change password"
          >
            🔑
          </button>
        )}
        {onLogout && (
          <button className="icon-btn" onClick={onLogout} title="Sign out" aria-label="Sign out">
            ⎋
          </button>
        )}
      </div>

      {settingsOpen && (
        <div className="settings-pop">
          <label className="settings-label" htmlFor="apibase">
            Backend base URL
          </label>
          <div className="settings-row">
            <input
              id="apibase"
              className="settings-input"
              value={draftBase}
              spellCheck={false}
              onChange={(e) => setDraftBase(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === 'Enter') {
                  onApiBaseChange(draftBase);
                  setSettingsOpen(false);
                }
              }}
              placeholder="http://localhost:8000"
            />
            <button
              className="settings-apply"
              onClick={() => {
                onApiBaseChange(draftBase);
                setSettingsOpen(false);
              }}
            >
              Apply
            </button>
          </div>
          {error && <div className="settings-error">{error}</div>}
          <div className="settings-hint">
            Also configurable at build time via <code>VITE_API_BASE</code>.
          </div>
        </div>
      )}
    </header>
  );
}

function Stat({
  label,
  value,
  accent,
}: {
  label: string;
  value: number | undefined;
  accent?: string;
}) {
  return (
    <div className="stat">
      <div className="stat-value" style={accent ? { color: accent } : undefined}>
        {value ?? '—'}
      </div>
      <div className="stat-label">{label}</div>
    </div>
  );
}
