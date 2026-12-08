// Preload runs in an isolated context with access to a small, safe API surface.
// The web app can feature-detect Electron via window.heimdall?.isElectron.
const { contextBridge, ipcRenderer } = require('electron');

contextBridge.exposeInMainWorld('heimdall', {
  isElectron: true,
  platform: process.platform,
  versions: {
    electron: process.versions.electron,
    chrome: process.versions.chrome,
    node: process.versions.node,
  },
  /** [{iface, address, kind: 'lan'|'tailscale'|'other'}] — this machine's IPv4 addresses. */
  getLanAddresses: () => ipcRenderer.invoke('jed:lan-addresses'),
  // Reserved for future main<->renderer messaging.
  send: (channel, payload) => ipcRenderer.send(channel, payload),
});
