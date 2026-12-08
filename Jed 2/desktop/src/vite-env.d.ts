/// <reference types="vite/client" />

interface ImportMetaEnv {
  readonly VITE_API_BASE?: string;
}

interface ImportMeta {
  readonly env: ImportMetaEnv;
}

interface Window {
  heimdall?: {
    isElectron: boolean;
    platform: string;
    versions: { electron: string; chrome: string; node: string };
    send: (channel: string, payload?: unknown) => void;
    getLanAddresses?: () => Promise<{ iface: string; address: string; kind: string }[]>;
  };
}
