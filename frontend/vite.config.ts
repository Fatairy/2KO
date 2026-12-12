import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';
import { evidenceFixtures } from './dev/evidenceFixtures.mjs';

declare const process: { env: Record<string, string | undefined> };

declare const process: { env: Record<string, string | undefined> }; // no @types/node here

// The FastAPI backend serves the production build at / and the API at /api.
// In development the Vite origin is http://127.0.0.1:5173, which is the default
// APP_ORIGIN accepted by the backend write guard. Open the dev app with that exact host.
// Parallel worktrees shift the ports with VITE_PORT and API_PORT.
// EVIDENCE_FIXTURES=<json> serves the evidence routes from a local fixture (dev/evidenceFixtures.mjs).
const env = (globalThis as { process?: { env: Record<string, string | undefined> } }).process?.env ?? {};

export default defineConfig({
  plugins: [react(), ...(env.EVIDENCE_FIXTURES ? [evidenceFixtures(env.EVIDENCE_FIXTURES)] : [])],
  server: {
    host: '127.0.0.1',
    port: Number(env.VITE_PORT ?? 5173),
    strictPort: true,
    proxy: {
      '/api': {
        target: `http://127.0.0.1:${env.API_PORT ?? 8000}`,
        changeOrigin: false,
      },
    },
  },
  build: {
    outDir: 'dist',
    emptyOutDir: true,
  },
});
