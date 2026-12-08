import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';
import { viteSingleFile } from 'vite-plugin-singlefile';

// base: './' makes built asset URLs relative so Electron can load dist/index.html
// over the file:// protocol in production.
//
// `--mode snapshot` produces a fully self-contained single-file build (all JS/CSS/assets
// inlined) in dist-snapshot/ — the base for scripts/export-snapshot.mjs, which bakes live
// data into it as a portable, backend-less HTML demo.
export default defineConfig(({ mode }) => {
  const snapshot = mode === 'snapshot';
  return {
    base: './',
    plugins: snapshot ? [react(), viteSingleFile()] : [react()],
    server: {
      port: 5174, // 5173 is the original Jed desktop — both can run side by side
      strictPort: true,
      host: '127.0.0.1',
    },
    build: {
      outDir: snapshot ? 'dist-snapshot' : 'dist',
      chunkSizeWarningLimit: 1500,
      ...(snapshot ? { assetsInlineLimit: 100_000_000 } : {}),
    },
  };
});
