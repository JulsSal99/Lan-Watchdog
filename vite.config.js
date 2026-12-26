import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

export default defineConfig({
  root: "frontend",
  base: "./",
  plugins: [react()],
  server: {
    proxy: {
      "/api": "http://127.0.0.1:5000",
      "/static": "http://127.0.0.1:5000"
    }
  },
  build: {
    outDir: "../static/react",
    emptyOutDir: true,
    manifest: "manifest.json"
  }
});
