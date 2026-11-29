import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';
import path from 'path';

// https://vitejs.dev/config/
export default defineConfig({
  plugins: [react()],
  resolve: {
    alias: {
      '@': path.resolve(__dirname, './src'),
    },
  },
  server: {
    port: 5173,
    host: '127.0.0.1',
  },
  build: {
    chunkSizeWarningLimit: 900,
    rollupOptions: {
      output: {
        manualChunks(id) {
          if (!id.includes('node_modules')) return undefined;
          if (id.includes('zrender')) return 'vendor-zrender';
          if (id.includes('echarts')) return 'vendor-echarts';
          if (id.includes('@xyflow')) return 'vendor-xyflow';
          if (id.includes('lucide-react')) return 'vendor-icons';
          if (id.includes('axios')) return 'vendor-http';
          if (
            id.includes('react-router') ||
            id.includes('react-dom') ||
            id.includes('scheduler') ||
            id.includes(`${path.sep}react${path.sep}`) ||
            id.includes('/react/')
          ) {
            return 'vendor-react';
          }
          return undefined;
        },
      },
    },
  },
});
