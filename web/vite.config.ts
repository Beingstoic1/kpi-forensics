import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// Relative base + hash routing: the same build works on GitHub Pages (/kpi-forensics/),
// any static host, or a local file server.
export default defineConfig({
  base: "./",
  plugins: [react()],
  build: {
    rollupOptions: {
      output: { manualChunks: { recharts: ["recharts"], react: ["react", "react-dom", "react-router-dom"] } },
    },
  },
});
