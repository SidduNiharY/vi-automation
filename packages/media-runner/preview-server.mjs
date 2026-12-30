#!/usr/bin/env node
/**
 * Read-only loopback preview server for `vi-preview` (127.0.0.1:18301, VSEC-02).
 */

import fs from "node:fs";
import http from "node:http";
import path from "node:path";

const host = process.env.HOST || "0.0.0.0";
const port = Number(process.env.PORT || "18301");
const outDir = path.resolve("/data/render-out");

const server = http.createServer((req, res) => {
  const urlPath = (req.url || "/").split("?")[0];
  if (urlPath === "/" || urlPath === "/health") {
    let files = [];
    try {
      if (fs.existsSync(outDir)) {
        files = fs
          .readdirSync(outDir)
          .filter((name) => !name.startsWith("."))
          .sort();
      }
    } catch {
      files = [];
    }
    res.writeHead(200, { "Content-Type": "application/json; charset=utf-8" });
    res.end(JSON.stringify({ service: "vi-preview", status: "ok", artifacts: files }));
    return;
  }

  res.writeHead(404, { "Content-Type": "application/json; charset=utf-8" });
  res.end(JSON.stringify({ error: "not_found" }));
});

server.listen(port, host, () => {
  console.log(JSON.stringify({ service: "vi-preview", status: "listening", host, port }));
});

const shutdown = () => {
  server.close(() => process.exit(0));
};
process.on("SIGTERM", shutdown);
process.on("SIGINT", shutdown);
