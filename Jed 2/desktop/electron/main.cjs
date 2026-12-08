// Electron main process. Wraps the built Vite app in a native desktop window.
// In dev it loads the running Vite dev server; in production it loads the
// bundled dist/index.html over file://.
const { app, BrowserWindow, shell, ipcMain } = require('electron');
const path = require('path');
const os = require('os');

// app.isPackaged is false when launched via `electron .` against source,
// true inside a packaged binary.
const isDev = !app.isPackaged;
const DEV_SERVER_URL = process.env.VITE_DEV_SERVER_URL || 'http://127.0.0.1:5174';

function createWindow() {
  const win = new BrowserWindow({
    width: 1600,
    height: 1000,
    minWidth: 1100,
    minHeight: 700,
    backgroundColor: '#0a0e14',
    title: 'Jed 2',
    autoHideMenuBar: true,
    webPreferences: {
      preload: path.join(__dirname, 'preload.cjs'),
      contextIsolation: true,
      nodeIntegration: false,
      sandbox: true,
    },
  });

  if (isDev) {
    win.loadURL(DEV_SERVER_URL);
    win.webContents.openDevTools({ mode: 'detach' });
  } else {
    win.loadFile(path.join(__dirname, '..', 'dist', 'index.html'));
  }

  // Open any external links (e.g. tile attribution) in the OS browser rather
  // than a new Electron window.
  win.webContents.setWindowOpenHandler(({ url }) => {
    if (url.startsWith('http')) shell.openExternal(url);
    return { action: 'deny' };
  });
}

// This Mac's IPv4 addresses, so the UI can tell the user what to type into the phone app.
// Ranked: home/office LAN first, then Tailscale (100.64.0.0/10), then anything else.
function classify(addr) {
  const [a, b] = addr.split('.').map(Number);
  if (a === 192 && b === 168) return 'lan';
  if (a === 10) return 'lan';
  if (a === 172 && b >= 16 && b <= 31) return 'lan';
  if (a === 100 && b >= 64 && b <= 127) return 'tailscale';
  if (a === 169 && b === 254) return 'link-local';
  return 'other';
}
const RANK = { lan: 0, tailscale: 1, other: 2, 'link-local': 3 };

ipcMain.handle('jed:lan-addresses', () => {
  const out = [];
  for (const [name, infos] of Object.entries(os.networkInterfaces())) {
    for (const i of infos || []) {
      if (i.family !== 'IPv4' || i.internal) continue;
      out.push({ iface: name, address: i.address, kind: classify(i.address) });
    }
  }
  // Prefer the primary Wi-Fi/Ethernet (en0, en1…) within the same kind.
  out.sort(
    (x, y) =>
      RANK[x.kind] - RANK[y.kind] ||
      Number(!x.iface.startsWith('en')) - Number(!y.iface.startsWith('en')) ||
      x.iface.localeCompare(y.iface)
  );
  return out.filter((x) => x.kind !== 'link-local');
});

app.whenReady().then(() => {
  createWindow();
  app.on('activate', () => {
    if (BrowserWindow.getAllWindows().length === 0) createWindow();
  });
});

app.on('window-all-closed', () => {
  if (process.platform !== 'darwin') app.quit();
});
