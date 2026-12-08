import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { AgGridReact } from 'ag-grid-react';
import type {
  ColDef,
  GridApi,
  GridReadyEvent,
  ICellRendererParams,
  RowClickedEvent,
  RowStyle,
  ValueFormatterParams,
  CellClassParams,
  RowClassParams,
} from 'ag-grid-community';
import type { Entity } from '../types';
import { signalColor } from '../theme';
import { typeGlyphHtml } from './mapIcons';
import {
  approxDistanceLabel,
  downloadTextFile,
  fmtDistance,
  fmtUtc,
  haversineM,
  isoToMs,
  plainName,
  relativeTime,
} from '../utils';

interface DataStudioProps {
  entities: Entity[];
  selected: Entity | null;
  onSelect: (e: Entity | null) => void;
  loading: boolean;
  error: string | null;
  collapsed: boolean;
  onToggleCollapse: () => void;
}

/** One grid row per DEVICE (entity). */
interface EntityRow {
  key: string;
  device: string;
  proximity: string;
  last_ago: string;
  signal_class: string;
  category: string;
  vendor: string | null;
  model: string | null;
  entity_name: string | null;
  identifier: string | null;
  detection_count: number;
  rssi_last: number | null;
  rssi_max: number | null;
  first_seen: string;
  last_seen: string;
  first_epoch: number;
  last_epoch: number;
  distinct_locations: number;
  time_buckets: number;
  span_m: number;
  persistent: boolean;
  __entity: Entity;
}

function entityKey(e: Entity): string {
  return `${e.signal_class}:${e.query_id ?? e.identifier ?? 'unknown'}`;
}

/** Category cell: the category glyph (class-colored) next to its label.
 *  Must return JSX — ag-grid-react renders a cellRenderer function as a React
 *  component, so returning a raw DOM node crashes React. */
function categoryCellRenderer(p: ICellRendererParams<EntityRow, string>) {
  const cat = String(p.value ?? p.data?.signal_class ?? '');
  return (
    <span className="hd-cat-cell">
      <span
        className="hd-cat-glyph"
        dangerouslySetInnerHTML={{ __html: typeGlyphHtml(cat, 14) }}
      />
      <span className="hd-cat-label">{cat}</span>
    </span>
  );
}

/** Device cell: category glyph + the plain-language device name. */
function deviceCellRenderer(p: ICellRendererParams<EntityRow, string>) {
  const cat = String(p.data?.category ?? p.data?.signal_class ?? '');
  return (
    <span className="hd-cat-cell">
      <span
        className="hd-cat-glyph"
        dangerouslySetInnerHTML={{ __html: typeGlyphHtml(cat, 14) }}
      />
      <span className="hd-cat-label">{p.value}</span>
    </span>
  );
}

function toRow(e: Entity): EntityRow {
  return {
    key: entityKey(e),
    device: plainName(e),
    // Drones broadcast their own GPS — use the real phone→drone distance, not an RSSI guess.
    proximity:
      e.signal_class === 'DRONE' && e.drone_location && e.last_location
        ? `~${fmtDistance(haversineM(e.last_location, e.drone_location))}`
        : approxDistanceLabel(e.rssi_last),
    last_ago: relativeTime(e.last_seen),
    signal_class: e.signal_class,
    category: e.category ?? e.signal_class,
    vendor: e.vendor ?? null,
    model: e.model ?? null,
    entity_name: e.entity_name,
    identifier: e.identifier,
    detection_count: e.detection_count,
    rssi_last: e.rssi_last,
    rssi_max: e.rssi_max,
    first_seen: fmtUtc(isoToMs(e.first_seen)),
    last_seen: fmtUtc(isoToMs(e.last_seen)),
    first_epoch: isoToMs(e.first_seen),
    last_epoch: isoToMs(e.last_seen),
    distinct_locations: e.distinct_locations,
    time_buckets: e.time_buckets,
    span_m: Math.round(e.span_m),
    persistent: e.persistent,
    __entity: e,
  };
}

export default function DataStudio({
  entities,
  selected,
  onSelect,
  loading,
  error,
  collapsed,
  onToggleCollapse,
}: DataStudioProps) {
  const gridApiRef = useRef<GridApi<EntityRow> | null>(null);
  const [quickFilter, setQuickFilter] = useState('');
  const [technical, setTechnical] = useState(false);

  const rowData = useMemo<EntityRow[]>(() => entities.map(toRow), [entities]);
  const selectedKey = selected ? entityKey(selected) : null;

  const columnDefs = useMemo<ColDef<EntityRow>[]>(
    () => [
      // ---- Plain-language columns (always shown) ----
      {
        field: 'device',
        headerName: 'Device',
        minWidth: 210,
        flex: 1,
        cellRenderer: deviceCellRenderer,
      },
      {
        field: 'proximity',
        headerName: 'Distance (approx.)',
        minWidth: 130,
        cellStyle: (p: CellClassParams<EntityRow, string>) => {
          const r = p.data?.rssi_last;
          const color = r == null ? '#9fb2c4' : r > -55 ? '#ff2d55' : r > -75 ? '#ffb300' : '#9fb2c4';
          return { color, fontWeight: 600 };
        },
      },
      {
        field: 'last_ago',
        headerName: 'Last seen',
        minWidth: 120,
        comparator: (_a, _b, na, nb) => (na.data?.last_epoch ?? 0) - (nb.data?.last_epoch ?? 0),
      },
      {
        field: 'detection_count',
        headerName: 'Times seen',
        type: 'numericColumn',
        minWidth: 120,
        sort: 'desc',
        valueFormatter: (p: ValueFormatterParams<EntityRow, number>) =>
          p.value == null ? '' : Number(p.value).toLocaleString(),
      },
      {
        field: 'persistent',
        headerName: 'Follower?',
        minWidth: 105,
        valueFormatter: (p: ValueFormatterParams<EntityRow, boolean>) =>
          p.value ? '⚠ yes' : '',
        cellStyle: (p: CellClassParams<EntityRow, boolean>) =>
          p.value ? { color: '#ff2d55', fontWeight: 700 } : undefined,
      },
      // ---- Technical columns (hidden in Simple view; still exported) ----
      {
        field: 'signal_class',
        headerName: 'Class',
        hide: !technical,
        minWidth: 84,
        cellStyle: (p: CellClassParams<EntityRow, string>) => ({
          color: signalColor(String(p.value)),
          fontWeight: 700,
        }),
      },
      { field: 'category', headerName: 'Category', hide: !technical, minWidth: 128, cellRenderer: categoryCellRenderer },
      { field: 'vendor', headerName: 'Vendor', hide: !technical, minWidth: 150 },
      { field: 'model', headerName: 'Model', hide: !technical, minWidth: 170 },
      { field: 'entity_name', headerName: 'Adv. name', hide: !technical, minWidth: 140 },
      { field: 'identifier', headerName: 'MAC / RID (hashed)', hide: !technical, minWidth: 160 },
      { field: 'rssi_last', headerName: 'RSSI last', hide: !technical, type: 'numericColumn', minWidth: 105 },
      { field: 'rssi_max', headerName: 'RSSI max', hide: !technical, type: 'numericColumn', minWidth: 105 },
      { field: 'distinct_locations', headerName: 'Locations', hide: !technical, type: 'numericColumn', minWidth: 110 },
      { field: 'time_buckets', headerName: 'Windows', hide: !technical, type: 'numericColumn', minWidth: 100 },
      { field: 'span_m', headerName: 'Span (m)', hide: !technical, type: 'numericColumn', minWidth: 100 },
      {
        field: 'first_seen',
        headerName: 'First seen',
        hide: !technical,
        minWidth: 170,
        comparator: (_a, _b, na, nb) => (na.data?.first_epoch ?? 0) - (nb.data?.first_epoch ?? 0),
      },
      {
        field: 'last_seen',
        headerName: 'Last seen (exact)',
        hide: !technical,
        minWidth: 170,
        comparator: (_a, _b, na, nb) => (na.data?.last_epoch ?? 0) - (nb.data?.last_epoch ?? 0),
      },
    ],
    [technical]
  );

  const defaultColDef = useMemo<ColDef<EntityRow>>(
    () => ({ sortable: true, resizable: true, filter: true, minWidth: 90 }),
    []
  );

  const onGridReady = useCallback((e: GridReadyEvent<EntityRow>) => {
    gridApiRef.current = e.api;
  }, []);

  const onRowClicked = useCallback(
    (e: RowClickedEvent<EntityRow>) => {
      const ent = e.data?.__entity;
      if (ent) onSelect(ent);
    },
    [onSelect]
  );

  // Highlight + scroll to the row matching the map selection.
  const getRowStyle = useCallback(
    (p: RowClassParams<EntityRow>): RowStyle | undefined =>
      p.data && p.data.key === selectedKey
        ? { background: 'rgba(94,234,212,0.16)' }
        : undefined,
    [selectedKey]
  );

  useEffect(() => {
    const api = gridApiRef.current;
    if (!api) return;
    api.redrawRows();
    if (!selectedKey) return;
    api.forEachNode((node) => {
      if (node.data?.key === selectedKey && node.rowIndex != null) {
        api.ensureIndexVisible(node.rowIndex, 'middle');
      }
    });
  }, [selectedKey, rowData]);

  const exportCsv = useCallback(() => {
    gridApiRef.current?.exportDataAsCsv({ fileName: `jed2_devices_${Date.now()}.csv` });
  }, []);

  const exportJson = useCallback(() => {
    const api = gridApiRef.current;
    if (!api) return;
    const rows: Omit<EntityRow, '__entity'>[] = [];
    api.forEachNodeAfterFilterAndSort((node) => {
      if (node.data) {
        const { __entity, ...rest } = node.data;
        void __entity;
        rows.push(rest);
      }
    });
    downloadTextFile(
      `jed2_devices_${Date.now()}.json`,
      JSON.stringify(rows, null, 2),
      'application/json'
    );
  }, []);

  return (
    <section className={`data-studio${collapsed ? ' collapsed' : ''}`}>
      <div className="studio-header">
        <button
          className="collapse-btn"
          onClick={onToggleCollapse}
          title={collapsed ? 'Expand device table' : 'Collapse device table'}
        >
          {collapsed ? '▲' : '▼'}
        </button>
        <span className="studio-title">DEVICES</span>
        <span className="studio-count">{rowData.length} distinct</span>

        {!collapsed && (
          <>
            <input
              className="quick-filter"
              placeholder="Filter devices (name, MAC, class)…"
              value={quickFilter}
              onChange={(e) => setQuickFilter(e.target.value)}
              spellCheck={false}
            />
            <div className="studio-actions">
              <button
                className="export-btn"
                onClick={() => setTechnical((t) => !t)}
                title="Toggle plain-language view vs full technical columns"
              >
                {technical ? '↩ Simple view' : '⚙ Technical view'}
              </button>
              <button className="export-btn" onClick={exportCsv} disabled={!rowData.length}>
                ⬇ CSV
              </button>
              <button className="export-btn" onClick={exportJson} disabled={!rowData.length}>
                ⬇ JSON
              </button>
            </div>
          </>
        )}
      </div>

      {!collapsed && (
        <div className="studio-grid ag-theme-quartz-dark">
          {error && rowData.length === 0 ? (
            <div className="grid-overlay error">Backend error: {error}</div>
          ) : rowData.length === 0 && !loading ? (
            <div className="grid-overlay">No devices in the selected window.</div>
          ) : (
            <AgGridReact<EntityRow>
              rowData={rowData}
              columnDefs={columnDefs}
              defaultColDef={defaultColDef}
              onGridReady={onGridReady}
              onRowClicked={onRowClicked}
              getRowStyle={getRowStyle}
              quickFilterText={quickFilter}
              animateRows
              enableCellTextSelection
              suppressDragLeaveHidesColumns
              rowHeight={30}
              headerHeight={34}
            />
          )}
        </div>
      )}
    </section>
  );
}
