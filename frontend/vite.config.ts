import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

// In production the build is written into the Django project, which serves it (WhiteNoise).
// In development `npm run dev` proxies /api to the Django dev server.
export default defineConfig({
  plugins: [react()],
  build: { outDir: "../backend/frontend_dist", emptyOutDir: true },
  server: { proxy: { "/api": "http://127.0.0.1:8000" } },
});
