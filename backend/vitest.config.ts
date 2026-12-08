import { defineConfig } from 'vitest/config';

export default defineConfig({
  css: {
    postcss: {
      plugins: [],
    },
  },
  test: {
    globals: true,
    environment: 'node',
    include: ['tests/**/*.{test,spec}.{ts,tsx,js,jsx}'],
    setupFiles: ['tests/setup/testEnv.ts'],
    coverage: {
      provider: 'v8',
      // Preserve coverage of untested files after the Vitest 4 migration.
      include: ['**/*.{js,cjs,mjs,ts,cts,mts,tsx,jsx}'],
      reporter: ['text', 'json', 'html'],
      exclude: ['node_modules/', 'dist/', '**/*.test.ts', '**/*.spec.ts', 'src/scripts/'],
    },
  },
});
