import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

const root = path.dirname(fileURLToPath(import.meta.url));
const dataDir = path.resolve(root, "../data");

function serveRepoData() {
  return {
    name: "serve-repo-data",
    configureServer(server) {
      server.middlewares.use((req, res, next) => {
        const url = req.url?.split("?")[0] || "";
        if (!url.startsWith("/data/")) return next();
        const rel = decodeURIComponent(url.slice("/data/".length));
        const file = path.resolve(dataDir, rel);
        if (!file.startsWith(dataDir) || !fs.existsSync(file) || !fs.statSync(file).isFile()) {
          res.statusCode = 404;
          res.end("not found");
          return;
        }
        res.setHeader("Content-Type", "application/json; charset=utf-8");
        fs.createReadStream(file).pipe(res);
      });
    },
  };
}

export default defineConfig({
  base: "./",
  plugins: [react(), serveRepoData()],
  server: {
    proxy: {
      // Evita CORS en local al consultar BSD desde el navegador
      "/bsd-api": {
        target: "https://sports.bzzoiro.com",
        changeOrigin: true,
        rewrite: (p) => p.replace(/^\/bsd-api/, "/api/v2"),
      },
    },
  },
});
