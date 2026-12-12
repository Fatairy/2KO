import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';

// The FastAPI backend serves the production build at / and the API at /api.
// In development the Vite origin is http://127.0.0.1:5173, which is the default
// APP_ORIGIN accepted by the backend write guard. Open the dev app with that exact host.
export default defineConfig({
  plugins: [react()],
  server: {
    host: '127.0.0.1',
    port: 5173,
    strictPort: true,
    proxy: {
      '/api': {
        target: 'http://127.0.0.1:8000',
        changeOrigin: false,
      },
    },
  },
  build: {
    outDir: 'dist',
    emptyOutDir: true,
  },
});
