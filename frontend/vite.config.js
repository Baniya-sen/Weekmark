import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

const apiProxy = {
  target: "http://127.0.0.1:8000",
  changeOrigin: true,
  bypass(req) {
    if (req.method === "GET" && req.headers.accept?.includes("text/html")) {
      return req.url;
    }
  },
};

export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: {
      "/app-config": "http://127.0.0.1:8000",
      "/organization": apiProxy,
      "/auth": apiProxy,
      "/employees": apiProxy,
    },
  },
});
