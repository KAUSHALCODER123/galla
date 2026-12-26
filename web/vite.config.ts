import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

export default defineConfig({
  plugins: [react()],
  // The app shows cowork/agent.md, which is outside this folder.
  server: { fs: { allow: [".."] }, port: 5173, strictPort: true, proxy: { "/api": "http://127.0.0.1:8000", "/mcp": "http://127.0.0.1:8000" } },
});
