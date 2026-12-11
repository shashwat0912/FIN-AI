import { defineConfig } from "vitest/config";
import react from "@vitejs/plugin-react";
import path from "path";

export default defineConfig({
  plugins: [react()],
  test: {
    globals: true,
    environment: "happy-dom",
    setupFiles: ["./frontend/test/setup.ts"],
    include: [
      "frontend/**/*.test.ts",
      "frontend/**/*.test.tsx",
      "frontend/**/*.spec.ts",
      "frontend/**/*.spec.tsx",
    ],
    exclude: ["backend/**", "dist/**", "node_modules/**"],
    coverage: {
      provider: "v8",
      // Vitest 4 no longer includes untested files by default.
      include: ["**/*.{js,cjs,mjs,ts,cts,mts,tsx,jsx}"],
      reporter: ["text", "json", "html"],
      exclude: [
        "node_modules/",
        "dist/",
        "**/*.test.ts",
        "**/*.test.tsx",
        "**/*.spec.ts",
        "**/*.spec.tsx",
        "frontend/test/",
        "frontend/main.tsx",
        "frontend/vite-env.d.ts",
      ],
    },
  },
  resolve: {
    alias: {
      "@": path.resolve(__dirname, "./frontend"),
    },
  },
});
