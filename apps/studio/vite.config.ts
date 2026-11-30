import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

function cspPlugin() {
  return {
    name: "owvn-csp",
    transformIndexHtml(html: string, context: { server?: unknown }) {
      const connect = context.server
        ? "'self' http://localhost:5173 ws://localhost:5173"
        : "'self'";
      return html.replace("__OWVN_CONNECT__", connect);
    },
  };
}

export default defineConfig({
  base: "./",
  plugins: [react(), cspPlugin()],
  server: { port: 5173, strictPort: true },
  build: {
    outDir: "dist",
    emptyOutDir: true,
    rollupOptions: {
      output: {
        manualChunks: {
          flow: ["@xyflow/react"],
        },
      },
    },
  },
});
