import { useEffect, useMemo, useState } from 'react';

// Corner card telling the user exactly what to type into the phone app's
// Settings → Backend URL so it can upload. Hideable; the choice persists.

const HIDDEN_KEY = 'jed2.uploadBadgeHidden';

interface Addr {
  iface: string;
  address: string;
  kind: string;
}

function parseBase(apiBase: string): { host: string; port: string; scheme: string } {
  try {
    const u = new URL(/^https?:\/\//i.test(apiBase) ? apiBase : `http://${apiBase}`);
    return {
      host: u.hostname,
      port: u.port || (u.protocol === 'https:' ? '443' : '80'),
      scheme: u.protocol.replace(':', ''),
    };
  } catch {
    return { host: 'localhost', port: '8000', scheme: 'http' };
  }
}

const isLoopback = (h: string) => h === 'localhost' || h === '127.0.0.1' || h === '::1' || h === '[::1]';

export default function PhoneUploadBadge({
  apiBase,
  healthy,
  compact = false,
}: {
  apiBase: string;
  healthy: boolean;
  /** One-line mode (used while a drone's detail panel is open). */
  compact?: boolean;
}) {
  const [hidden, setHidden] = useState<boolean>(() => {
    try {
      return localStorage.getItem(HIDDEN_KEY) === '1';
    } catch {
      return false;
    }
  });
  const [addrs, setAddrs] = useState<Addr[] | null>(null);
  const [copied, setCopied] = useState<string | null>(null);

  const setHiddenPersist = (v: boolean) => {
    setHidden(v);
    try {
      localStorage.setItem(HIDDEN_KEY, v ? '1' : '0');
    } catch {
      /* ignore */
    }
  };

  // Poll the OS for this Mac's addresses (Wi-Fi changes, VPN/Tailscale up/down).
  useEffect(() => {
    const get = window.heimdall?.getLanAddresses;
    if (!get) return;
    let alive = true;
    const load = () =>
      get()
        .then((a) => alive && setAddrs(a))
        .catch(() => alive && setAddrs([]));
    load();
    const id = window.setInterval(load, 15_000);
    return () => {
      alive = false;
      window.clearInterval(id);
    };
  }, []);

  const { host, port, scheme } = parseBase(apiBase);

  // If the desktop talks to a backend on THIS machine, the phone needs this machine's
  // network address. If it talks to a remote host, the phone should use that same host.
  const urls = useMemo(() => {
    if (!isLoopback(host)) return [{ url: `${scheme}://${host}:${port}`, label: 'backend' }];
    return (addrs ?? []).map((a) => ({
      url: `http://${a.address}:${port}`,
      label: a.kind === 'tailscale' ? 'Tailscale (works off-site)' : a.kind === 'lan' ? `Wi-Fi / LAN · ${a.iface}` : a.iface,
    }));
  }, [addrs, host, port, scheme]);

  const copy = (u: string) => {
    navigator.clipboard?.writeText(u).then(
      () => {
        setCopied(u);
        window.setTimeout(() => setCopied(null), 1400);
      },
      () => undefined
    );
  };

  if (hidden) {
    return (
      <button
        className="upload-pill"
        onClick={() => setHiddenPersist(false)}
        title="Show the address to enter in the phone app"
      >
        📱 Phone upload IP
      </button>
    );
  }

  const primary = urls[0];
  const others = urls.slice(1);

  return (
    <div className={`upload-badge${compact ? ' compact' : ''}`} role="status">
      <div className="upload-head">
        <span className={`upload-dot${healthy ? ' ok' : ''}`} title={healthy ? 'Backend reachable' : 'Backend not reachable'} />
        <span className="upload-title">PHONE UPLOAD ADDRESS</span>
        <button className="upload-hide" onClick={() => setHiddenPersist(true)} title="Hide (bring it back from the 📱 button)">
          ✕
        </button>
      </div>

      {primary ? (
        <button className="upload-url" onClick={() => copy(primary.url)} title="Click to copy">
          {primary.url}
          <span className="upload-copy">{copied === primary.url ? 'copied ✓' : 'copy'}</span>
        </button>
      ) : addrs === null && isLoopback(host) && !window.heimdall?.getLanAddresses ? (
        <div className="upload-note">Open the Jed 2 desktop app to detect this computer’s IP.</div>
      ) : (
        <div className="upload-note">No network connection found. Join Wi-Fi to upload from a phone.</div>
      )}
      {primary && !compact && <div className="upload-sub">{primary.label}</div>}

      {!compact && others.length > 0 && (
        <div className="upload-others">
          {others.map((o) => (
            <button key={o.url} className="upload-alt" onClick={() => copy(o.url)} title={o.label}>
              {o.url} <span className="upload-sub">· {copied === o.url ? 'copied ✓' : o.label}</span>
            </button>
          ))}
        </div>
      )}

      {!compact && <div className="upload-help">
        In the phone app, open <b>Settings → Backend URL</b> and enter this address. The phone has to be on the same Wi-Fi as this computer.
      </div>}
    </div>
  );
}
