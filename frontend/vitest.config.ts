import { defineConfig } from 'vitest/config';
import react from '@vitejs/plugin-react';

export default defineConfig({
  plugins: [react()],
  test: {
    globals: true,
    environment: 'jsdom',
    setupFiles: ['./src/test/setup.ts'],
    // React Spectrum ships raw .css imports; let Vite process them (as empty
    // modules) rather than letting Node try to load them directly.
    css: true,
    server: {
      deps: {
        inline: [/@adobe\/react-spectrum/, /@react-spectrum\//, /@react-aria\//, /@spectrum-icons\//],
      },
    },
    exclude: ['node_modules', 'dist', 'tests/e2e/**'],
  },
});
