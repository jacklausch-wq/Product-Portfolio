// Remote ID (RID) hashing. Every drone identifier is shown, searched and exported only as a
// keyed hash. Raw serials never reach the UI.
//
// MUST stay byte-identical to the phone app's RidHash.kt and to scripts/export-snapshot.mjs:
//   normalized = raw.trim()
//   already hashed (matches HASHED_RE)          -> returned unchanged (idempotent)
//   hex12      = HMAC-SHA256(key "jed-rid-v1", UTF-8(normalized.toUpperCase()))[0..12] (lowercase)
//   serial     = "<MFR>-<hex12>" when the 4-char CTA-2063-A manufacturer code is a known one
//                (so the make still decodes), otherwise "RID-<hex12>"
//   operator   = "OP-<hex12>"
// Test vector: "1581F5FKD229400EBB4R" -> "1581-c0d334f91ece".

import { MFR_CODES } from './droneIntel';

const KEY = 'jed-rid-v1';
export const HASHED_RE = /^(?:[0-9A-Z]{4}|RID|OP)-[0-9a-f]{12}$/;

let keyPromise: Promise<CryptoKey> | null = null;
function hmacKey(): Promise<CryptoKey> {
  keyPromise ??= crypto.subtle.importKey(
    'raw',
    new TextEncoder().encode(KEY),
    { name: 'HMAC', hash: 'SHA-256' },
    false,
    ['sign']
  );
  return keyPromise;
}

const cache = new Map<string, string>();

async function hex12(normalizedUpper: string): Promise<string> {
  const sig = await crypto.subtle.sign('HMAC', await hmacKey(), new TextEncoder().encode(normalizedUpper));
  return Array.from(new Uint8Array(sig).slice(0, 6), (b) => b.toString(16).padStart(2, '0')).join('');
}

/** Hash a drone serial / UAS ID. Null-safe; idempotent on already-hashed values. */
export async function hashSerial(raw: string | null | undefined): Promise<string | null> {
  if (raw == null) return null;
  const norm = raw.trim();
  if (!norm) return norm;
  if (HASHED_RE.test(norm)) return norm;
  const hit = cache.get('s:' + norm);
  if (hit) return hit;
  const up = norm.toUpperCase();
  const prefix = up.length >= 5 && MFR_CODES[up.slice(0, 4)] ? up.slice(0, 4) : 'RID';
  const out = `${prefix}-${await hex12(up)}`;
  cache.set('s:' + norm, out);
  return out;
}

/** Hash an operator ID (FAA/CAA registration). */
export async function hashOperator(raw: string | null | undefined): Promise<string | null> {
  if (raw == null) return null;
  const norm = raw.trim();
  if (!norm || HASHED_RE.test(norm)) return norm;
  return `OP-${await hex12(norm.toUpperCase())}`;
}
