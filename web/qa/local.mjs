import { createServer } from "node:http";
import { readFileSync, readdirSync } from "node:fs";
import { extname } from "node:path";
import { once } from "node:events";

// Serve only the built files and an anonymous synthetic session.
export async function local() {
  const files = new Set(
    readdirSync("build", { recursive: true }).map((s) =>
      s.replaceAll("\\", "/"),
    ),
  );
  const types = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css",
    ".js": "text/javascript",
    ".webm": "video/webm",
    ".svg": "image/svg+xml",
    ".jpg": "image/jpeg",
    ".woff2": "font/woff2",
    ".txt": "text/plain",
    ".xml": "application/xml",
  };
  const server = createServer((req, res) => {
    let path = new URL(req.url, "http://localhost").pathname.slice(1);
    if (path === "api/v1/me") {
      res.writeHead(401, { "content-type": "application/json" });
      res.end("{}");
      return;
    }
    if (path === "api/v1/auth/options") {
      res.writeHead(200, { "content-type": "application/json" });
      res.end('{"email":true,"google":true}');
      return;
    }
    if (["admin", "pilot", "login"].includes(path)) path = "app.html";
    if (!path || path.endsWith("/")) path += "index.html";
    const type = types[extname(path)];
    if (!type || !files.has(path)) {
      res.writeHead(404);
      res.end();
      return;
    }
    res.writeHead(200, { "content-type": type, "cache-control": "no-store" });
    res.end(readFileSync("build/" + path));
  });
  server.listen(0, "127.0.0.1");
  await once(server, "listening");
  return {
    url: "http://127.0.0.1:" + server.address().port,
    close() {
      server.close();
      server.closeAllConnections();
    },
  };
}
