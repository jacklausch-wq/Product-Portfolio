#!/usr/bin/env node
// Bake live Jed backend data into the single-file snapshot build, producing one
// portable HTML anyone can open locally (file://) and interact with like the real
// app — no backend, nothing piping in.
//
// Usage:  node scripts/export-snapshot.mjs [--api http://localhost:8000]
//                                          [--days 3] [--max-rows 50000]
//                                          [--out /path/to/jed-snapshot.html]
//
// Run `npm run snapshot` to build dist-snapshot/ and invoke this in one step.
// All DRONE records (full history) are always included; other signal classes are
// paged newest-first over the last --days, capped at --max-rows total.

import { readFileSync, writeFileSync, mkdirSync } from 'node:fs';
import { dirname, join, resolve } from 'node:path';
import { homedir } from 'node:os';
import { fileURLToPath } from 'node:url';
import { createHmac } from 'node:crypto';

// RID hashing — byte-identical to src/ridHash.ts and the phone's RidHash.kt. The baked HTML
// never contains a raw drone serial.
const MFR_CODES = { '1581': 'DJI' };
const HASHED_RE = /^(?:[0-9A-Z]{4}|RID|OP)-[0-9a-f]{12}$/;
function hashSerial(raw) {
  if (raw == null) return raw;
  const norm = String(raw).trim();
  if (!norm || HASHED_RE.test(norm)) return norm;
  const up = norm.toUpperCase();
  const hex = createHmac('sha256', 'jed-rid-v1').update(up, 'utf8').digest('hex').slice(0, 12);
  const prefix = up.length >= 5 && MFR_CODES[up.slice(0, 4)] ? up.slice(0, 4) : 'RID';
  return `${prefix}-${hex}`;
}
function hashRecord(r) {
  if (r.signal_class !== 'DRONE') return r;
  return { ...r, identifier: hashSerial(r.identifier), entity_name: hashSerial(r.entity_name) };
}

const argv = process.argv.slice(2);
function arg(name, fallback) {
  const i = argv.indexOf(`--${name}`);
  return i >= 0 && argv[i + 1] ? argv[i + 1] : fallback;
}

const API = arg('api', 'http://localhost:8000').replace(/\/+$/, '');
const DAYS = Number(arg('days', '3'));
const MAX_ROWS = Number(arg('max-rows', '50000'));
const today = new Date().toISOString().slice(0, 10);
const OUT = resolve(arg('out', join(homedir(), 'Desktop', `jed2-snapshot-${today}.html`)));
// The backend requires an account: JED_USER / JED_PASSWORD env vars.
const AUTH =
  process.env.JED_USER && process.env.JED_PASSWORD
    ? { Authorization: 'Basic ' + Buffer.from(`${process.env.JED_USER}:${process.env.JED_PASSWORD}`).toString('base64') }
    : {};

const WIDE_START = '2020-01-01T00:00:00Z';
const WIDE_END = new Date(Date.now() + 86_400_000).toISOString();
const PAGE_LIMIT = 5000; // backend hard cap per spatial-temporal request

async function getJson(path, params) {
  const url = new URL(`${API}${path}`);
  for (const [k, v] of Object.entries(params)) {
    if (v !== undefined && v !== null) url.searchParams.set(k, String(v));
  }
  const res = await fetch(url, { headers: { Accept: 'application/json', ...AUTH } });
  if (res.status === 401) throw new Error(`${path} -> 401: set JED_USER and JED_PASSWORD`);
  if (!res.ok) throw new Error(`${path} -> ${res.status} ${res.statusText}`);
  return res.json();
}

console.log(`Exporting Jed snapshot from ${API}`);

// 1) Full-range entity dump — supplies the static vendor/category/model enrichment
//    that can't be recomputed client-side (it needs raw adv bytes + OUI tables).
const entitiesFull = await getJson('/api/v1/query/entities', {
  start_time: WIDE_START,
  end_time: WIDE_END,
  limit: 10000,
});
const enrichment = {};
for (const e of entitiesFull.entities) {
  const id = e.signal_class === 'DRONE' ? hashSerial(e.identifier) : e.identifier;
  enrichment[`${e.signal_class}|${id ?? ''}`] = {
    vendor: e.vendor ?? null,
    category: e.category ?? null,
    model: e.model ?? null,
    details: e.details ?? {},
  };
}
console.log(`  enrichment: ${Object.keys(enrichment).length} entities`);

// 2) Every drone record ever — the point of the demo.
const droneDump = await getJson('/api/v1/query/spatial-temporal', {
  start_time: WIDE_START,
  end_time: WIDE_END,
  filter_type: 'DRONE',
  limit: PAGE_LIMIT,
});
console.log(`  drone records: ${droneDump.data.length}`);

// 3) Recent everything, paged newest-first with an end_time cursor.
const records = droneDump.data.map(hashRecord);
const seen = new Set(records.map((r) => `${r.timestamp}|${r.signal_class}|${r.identifier}`));
const sinceMs = Date.now() - DAYS * 86_400_000;
let cursorEnd = WIDE_END;
while (records.length < MAX_ROWS) {
  const page = await getJson('/api/v1/query/spatial-temporal', {
    start_time: new Date(sinceMs).toISOString(),
    end_time: cursorEnd,
    limit: PAGE_LIMIT,
  });
  if (page.data.length === 0) break;
  for (const raw of page.data) {
    const r = hashRecord(raw);
    const key = `${r.timestamp}|${r.signal_class}|${r.identifier}`;
    if (!seen.has(key)) {
      seen.add(key);
      records.push(r);
    }
  }
  const oldest = page.data[page.data.length - 1].timestamp;
  const next = new Date(Date.parse(oldest) - 1).toISOString();
  if (next >= cursorEnd) break; // no progress — bail rather than loop forever
  cursorEnd = next;
  if (page.data.length < PAGE_LIMIT) break; // window exhausted
  process.stdout.write(`  paging… ${records.length} records\r`);
}
console.log(`  total records baked: ${records.length}`);

// 4) Inject into the single-file build.
const here = dirname(fileURLToPath(import.meta.url));
const distFile = join(here, '..', 'dist-snapshot', 'index.html');
let html;
try {
  html = readFileSync(distFile, 'utf8');
} catch {
  console.error(`Missing ${distFile} — run "npm run snapshot" (or "vite build --mode snapshot") first.`);
  process.exit(1);
}

const payload = {
  exported_at: new Date().toISOString(),
  note: `Static Jed export — ${records.length} records, ${DAYS}d window + full drone history`,
  records,
  enrichment,
};
// <-escape so a stray "</script>" inside the data can't break out of the tag.
const json = JSON.stringify(payload).replace(/</g, '\\u003c');
const tag = `<script>window.__JED_SNAPSHOT__=${json};</script>`;
if (!html.includes('<head>')) {
  console.error('dist-snapshot/index.html has no <head> — unexpected build output.');
  process.exit(1);
}
html = html.replace('<head>', `<head>${tag}`);

mkdirSync(dirname(OUT), { recursive: true });
writeFileSync(OUT, html);
const mb = (Buffer.byteLength(html) / 1024 / 1024).toFixed(1);
console.log(`Wrote ${OUT} (${mb} MB)`);
