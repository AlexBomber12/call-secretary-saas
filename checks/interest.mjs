import assert from "node:assert/strict";
import { createServer } from "node:http";
import { openList } from "../deploy/server/interest.mjs";
const store = openList(":memory:");
const server = createServer(store.handle);
await new Promise((ok) => server.listen(0, "127.0.0.1", ok));
const address = "http://127.0.0.1:" + server.address().port + "/interest";
const entry = {
  email: "user@example.invalid",
  need: "both",
  locale: "en",
  consent: true,
};
async function send(data, origin = "https://hellofor.me") {
  const res = await fetch(address, {
    method: "POST",
    headers: { origin, "content-type": "application/json" },
    body: JSON.stringify(data),
  });
  assert.equal(await res.text(), "");
  return res.status;
}
try {
  assert.equal((await fetch(address)).status, 405);
  assert.equal(await send(entry, "https://other.invalid"), 403);
  for (const patch of [
    { email: "bad" },
    { email: "a@b..com" },
    { consent: false },
    { need: "private" },
    { locale: "de" },
    { note: "foo" },
  ])
    assert.equal(await send({ ...entry, ...patch }), 400);
  assert.equal(await send({ ...entry, email: "x".repeat(3000) }), 413);
  assert.equal(store.counts().total, 0);
  assert.deepEqual(
    await Promise.all([
      send(entry),
      send({ ...entry, email: "USER@Example.invalid", need: "in" }),
    ]),
    [202, 202],
  );
  assert.equal(store.counts().total, 1);
  store.remove(entry.email);
  assert.equal(store.counts().total, 0);
  assert.equal(await send(entry), 202);
  store.expire(Date.now() + 91 * 86400000);
  assert.equal(store.counts().total, 0);
  console.log(
    "Interest: consent, origin, validation, size, duplicate, removal, expiry",
  );
} finally {
  server.close();
  server.closeAllConnections();
  store.close();
}
