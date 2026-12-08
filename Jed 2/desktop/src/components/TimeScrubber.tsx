import { useMemo } from 'react';
import Slider from 'rc-slider';
import { DAY_MS, HOUR_MS, fmtUtc, fmtUtcTime } from '../utils';

// "All time" preset: everything the store could hold. The backend caps aggregation at the
// newest 60k rows in the window, so the practical effect with a filter (e.g. DRONE) is
// "every detection of that class, ever".
const ALL_TIME_START = Date.UTC(2020, 0, 1);

interface TimeScrubberProps {
  dayStart: number; // UTC midnight epoch-ms of the displayed day
  range: [number, number];
  onRangeChange: (range: [number, number]) => void;
  onShiftDay: (deltaDays: number) => void;
  loading: boolean;
}

function durationLabel(ms: number): string {
  const totalMin = Math.round(ms / 60000);
  const h = Math.floor(totalMin / 60);
  const m = totalMin % 60;
  if (h === 0) return `${m}m`;
  return m === 0 ? `${h}h` : `${h}h ${m}m`;
}

export default function TimeScrubber({
  dayStart,
  range,
  onRangeChange,
  onShiftDay,
  loading,
}: TimeScrubberProps) {
  const domainEnd = dayStart + DAY_MS;
  // A window wider than the displayed day = the All-time preset. Any day nav or
  // day-preset click drops back to a normal single-day window.
  const allTime = range[0] < dayStart || range[1] > domainEnd;

  const marks = useMemo(() => {
    const m: Record<number, React.ReactNode> = {};
    for (let h = 0; h <= 24; h += 3) {
      const t = dayStart + h * HOUR_MS;
      m[t] = <span className="scrub-mark">{String(h).padStart(2, '0')}:00</span>;
    }
    return m;
  }, [dayStart]);

  const handleChange = (value: number | number[]) => {
    if (Array.isArray(value) && value.length === 2) {
      onRangeChange([value[0], value[1]]);
    }
  };

  const setPreset = (startH: number, endH: number) =>
    onRangeChange([dayStart + startH * HOUR_MS, dayStart + endH * HOUR_MS]);

  const setAllTime = () => onRangeChange([ALL_TIME_START, Date.now() + HOUR_MS]);

  const dayLabel = fmtUtc(dayStart).slice(0, 10);
  // The window end can be exactly the next UTC midnight; show it as 24:00
  // rather than a confusing 00:00.
  const startLabel = fmtUtcTime(range[0]);
  const endLabel = range[1] >= domainEnd ? '24:00' : fmtUtcTime(range[1]);

  return (
    <footer className="scrubber">
      <div className="scrub-left">
        <button className="daynav" onClick={() => onShiftDay(-1)} title="Previous day">
          ‹
        </button>
        <div className="scrub-day">
          <span className="scrub-day-label">{allTime ? 'ALL TIME' : dayLabel}</span>
          <span className="scrub-day-sub">{allTime ? 'entire history' : 'UTC day'}</span>
        </div>
        <button className="daynav" onClick={() => onShiftDay(1)} title="Next day">
          ›
        </button>
      </div>

      <div className="scrub-slider">
        <div className="scrub-window">
          <span className="scrub-badge">TIME&nbsp;WINDOW</span>
          {allTime ? (
            <span className="scrub-range">everything ever recorded</span>
          ) : (
            <>
              <span className="scrub-range">
                {startLabel} → {endLabel}
              </span>
              <span className="scrub-dur">({durationLabel(range[1] - range[0])})</span>
            </>
          )}
          {loading && <span className="scrub-syncing">syncing…</span>}
        </div>
        {allTime ? (
          <div className="scrub-alltime-note">
            Showing the full history — use ‹ › or a day preset to narrow back down.
          </div>
        ) : (
          <Slider
            range
            min={dayStart}
            max={domainEnd}
            value={range}
            step={5 * 60 * 1000}
            marks={marks}
            allowCross={false}
            onChange={handleChange}
          />
        )}
      </div>

      <div className="scrub-presets">
        <button onClick={() => setPreset(0, 24)}>Full day</button>
        <button onClick={() => setPreset(0, 12)}>AM</button>
        <button onClick={() => setPreset(12, 24)}>PM</button>
        <button className={allTime ? 'active' : ''} onClick={setAllTime} title="Query the entire history">
          All time
        </button>
      </div>
    </footer>
  );
}
