// Isolated opt-in mailbox. No accounts, external providers, credentials or call routes.
import { DatabaseSync } from "node:sqlite";
import { createServer } from "node:http";
import { chmodSync, rmSync, readFileSync } from "node:fs";
import { pathToFileURL } from "node:url";
const day = 86400000;
function normalize(input) {
  if (typeof input !== "string") return;
  const value = input.trim().toLowerCase();
  if (value.length > 254 || value.includes("..") || value.includes(".@"))
    return;
  if (
    /^[a-z0-9_+-][a-z0-9._+-]{0,63}@(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}$/.test(
      value,
    )
  )
    return value;
}
export function openList(file) {
  const db = new DatabaseSync(file);
  db.exec(
    "PRAGMA secure_delete=ON; PRAGMA busy_timeout=2000; CREATE TABLE IF NOT EXISTS interest(email TEXT PRIMARY KEY,need TEXT NOT NULL,locale TEXT NOT NULL,created INTEGER NOT NULL,notice TEXT NOT NULL);",
  );
  const purge = db.prepare("DELETE FROM interest WHERE created<=?");
  function expire(now = Date.now()) {
    purge.run(now - 90 * day);
  }
  expire();
  const insert = db.prepare(
    "INSERT INTO interest VALUES(?,?,?,?,'invite-v1') ON CONFLICT(email) DO NOTHING",
  );
  const total = db.prepare("SELECT count(*) AS n FROM interest");
  const counts = () => ({
    total: total.get().n,
    groups: db
      .prepare(
        "SELECT need,locale,count(*) AS n FROM interest GROUP BY need,locale ORDER BY need,locale",
      )
      .all(),
  });
  const timer = setInterval(() => {
    try {
      expire();
    } catch {
      console.error("Retention failed");
    }
  }, 3600000);
  timer.unref();
  async function handle(req, res) {
    function done(code) {
      res.writeHead(code, { "Cache-Control": "no-store" });
      res.end();
    }
    if (req.url !== "/interest") return done(404);
    if (req.method !== "POST") return done(405);
    if (req.headers.origin !== "https://hellofor.me") return done(403);
    if (req.headers["content-type"]?.split(";")[0] !== "application/json")
      return done(415);
    if (Number(req.headers["content-length"]) > 1024) return done(413);
    let length = 0,
      bytes = [],
      entry;
    try {
      for await (const chunk of req) {
        length += chunk.length;
        if (length > 1024) return done(413);
        bytes.push(chunk);
      }
      entry = JSON.parse(Buffer.concat(bytes).toString("utf8"));
    } catch {
      return done(400);
    }
    const email = normalize(entry?.email);
    if (
      !email ||
      entry.consent !== true ||
      Object.keys(entry).length !== 4 ||
      !["in", "out", "both", "unspecified"].includes(entry.need) ||
      !["ru", "en", "it"].includes(entry.locale)
    )
      return done(400);
    try {
      const now = Date.now();
      if (
        total.get().n >= 10000 ||
        db
          .prepare("SELECT count(*) AS n FROM interest WHERE created>?")
          .get(now - day).n >= 500
      )
        return done(429);
      insert.run(email, entry.need, entry.locale, now);
      return done(202);
    } catch {
      return done(503);
    }
  }
  return {
    handle,
    expire,
    counts,
    close() {
      clearInterval(timer);
      db.close();
    },
    remove(input) {
      const email = normalize(input);
      if (!email) throw Error("Invalid address");
      db.prepare("DELETE FROM interest WHERE email=?").run(email);
    },
    contacts() {
      return db
        .prepare(
          "SELECT email,need,locale,datetime(created/1000,'unixepoch') AS utc FROM interest ORDER BY created",
        )
        .all();
    },
  };
}
if (
  process.argv[1] &&
  pathToFileURL(process.argv[1]).href === import.meta.url
) {
  process.umask(0o077);
  const list = openList("/data/requests.db");
  switch (process.argv[2]) {
    case "serve": {
      const path = "/ipc/interest.sock";
      rmSync(path, { force: true });
      const server = createServer(
        { requestTimeout: 5000, headersTimeout: 4000, maxHeaderSize: 4096 },
        list.handle,
      );
      server.listen(path, () => chmodSync(path, 0o660));
      break;
    }
    case "count":
      console.log(JSON.stringify(list.counts()));
      list.close();
      break;
    case "contacts":
      if (!process.stdout.isTTY) throw Error("Use a private terminal");
      console.table(list.contacts());
      list.close();
      break;
    case "forget":
      list.remove(readFileSync(0, "utf8"));
      list.close();
      break;
    default:
      list.close();
      throw Error("Unknown command");
  }
}
