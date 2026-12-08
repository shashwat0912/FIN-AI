import { defineConfig } from "vite";

export default defineConfig({
  build: {
    // Preserve Vite 5's browser compatibility without loading the unused server config.
    target: ["es2020", "edge88", "firefox78", "chrome87", "safari14"],
  },
});
