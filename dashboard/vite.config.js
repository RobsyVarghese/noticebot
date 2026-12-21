import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// In development, forward /api to the Flask server so the login cookie works.
export default defineConfig({
  plugins: [react()],
  server: { proxy: { "/api": "http://localhost:5000" } },
});
