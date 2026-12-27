import assert from "node:assert/strict";
import { readFileSync as read } from "node:fs";
import { chromium } from "@playwright/test";
import { local } from "./local.mjs";
const origin = "https://hellofor.me";
const languages = ["ru", "it", "en"];
const urls = languages.flatMap((lang) => [
  lang === "ru" ? "/" : "/" + lang + "/",
  ...["privacy", "cookies", "terms", "support", "refunds"].map(
    (doc) => "/" + lang + "/" + doc + ".html",
  ),
]);
const robots = read("build/robots.txt", "utf8");
assert(robots.includes("Sitemap: " + origin + "/sitemap.xml"));
const xml = read("build/sitemap.xml", "utf8");
assert.deepEqual(
  [...xml.matchAll(/<loc>(.*?)<\/loc>/g)].map((m) => m[1]).sort(),
  urls.map((path) => origin + path).sort(),
);
const server = await local();
let browser;
try {
  browser = await chromium.launch({ executablePath: process.env.BROWSER_PATH });
  const p = await browser.newPage({ javaScriptEnabled: false });
  const base = server.url;
  for (const url of urls) {
    const home = !url.endsWith("html");
    const lang = url === "/" ? "ru" : url.slice(1, 3);
    assert.equal((await p.goto(base + url)).status(), 200, url);
    assert.equal(await p.locator("html").getAttribute("lang"), lang, url);
    assert.equal(await p.locator("h1").count(), 1, url);
    assert.equal(
      await p.locator("link[rel=canonical]").getAttribute("href"),
      origin + url,
    );
    assert(
      (await p.locator("meta[name=description]").getAttribute("content"))
        .length > 25,
      url,
    );
    for (const l of [...languages, "x-default"]) {
      const alt = l === "x-default" ? "ru" : l;
      assert.equal(
        await p.locator('link[hreflang="' + l + '"]').getAttribute("href"),
        origin +
          (home
            ? alt === "ru"
              ? "/"
              : "/" + alt + "/"
            : url.replace("/" + lang + "/", "/" + alt + "/")),
      );
    }
    if (url.endsWith("/privacy.html"))
      assert.equal(await p.locator("#invite").count(), 1);
    if (home) {
      const text = await p.locator("main").innerText();
      assert.match(text, /ChatGPT/);
      assert.doesNotMatch(text, /отключены|disattivate|disabled/i);
      assert.equal(await p.locator("[data-invite]").count(), 1);
      assert.match(
        await p.locator("footer").innerText(),
        /приглашению|invito|invitation/i,
      );
      assert.equal(
        JSON.parse(
          await p.locator('script[type="application/ld+json"]').textContent(),
        ).url,
        origin + url,
      );
      assert.equal(await p.locator("footer a[hreflang]").count(), 3);
    }
  }
  console.log("18 public URLs verified without JavaScript");
  const a = await browser.newPage();
  const errors = [];
  a.on("pageerror", (e) => errors.push(e.message));
  a.setDefaultTimeout(5000);
  a.on("console", (m) => {
    if (/hydration/i.test(m.text())) errors.push(m.text());
  });
  for (const url of urls) {
    await a.goto(base + url);
    await a.addScriptTag({ path: "qa/node_modules/axe-core/axe.min.js" });
    const problems = await a.evaluate(async () =>
      (
        await window.axe.run({
          runOnly: {
            type: "tag",
            values: ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"],
          },
        })
      ).violations.map((v) => [
        v.id,
        v.nodes[0].target,
        v.nodes[0].failureSummary,
      ]),
    );
    if (problems.length) {
      console.error(url, problems);
      process.exitCode = 1;
    }
  }
  for (const [lang, width] of [
    ["ru", 320],
    ["en", 1366],
    ["it", 390],
  ]) {
    const c = await browser.newPage({
      viewport: { width, height: 760 },
      reducedMotion: "reduce",
    });
    c.setDefaultTimeout(4000);
    const sent = [];
    await c.route("**/interest", async (route) => {
      sent.push(route.request().postDataJSON());
      await route.fulfill({ status: sent.length === 1 ? 503 : 202, body: "" });
    });
    await c.goto(base + (lang === "ru" ? "/" : "/" + lang + "/"));
    const button = c.locator("[data-invite]");
    await button.click();
    const modal = c.locator("dialog[open]");
    await modal.waitFor();
    assert.equal(await modal.locator("input,select,textarea").count(), 2);
    assert.equal(await modal.locator("input[type=checkbox]").count(), 0);
    assert.equal(
      await modal.locator("a").getAttribute("href"),
      "/" + lang + "/privacy.html#invite",
    );
    assert.match(await modal.innerText(), /90/);
    assert.equal(sent.length, 0);
    assert(await modal.evaluate((e) => e.scrollWidth <= e.clientWidth));
    await c.addScriptTag({ path: "qa/node_modules/axe-core/axe.min.js" });
    assert.deepEqual(
      await c.evaluate(async () =>
        (
          await window.axe.run(document.querySelector("dialog"), {
            runOnly: {
              type: "tag",
              values: ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"],
            },
          })
        ).violations.map((v) => v.id),
      ),
      [],
    );
    await c.screenshot({ path: "test-results/invite-" + lang + ".png" });
    await modal.locator("input[type=email]").fill("invalid");
    await modal.locator("button[type=submit]").click();
    assert.equal(sent.length, 0);
    await modal.locator("select").selectOption("both");
    await modal.locator("input[type=email]").fill("tester@example.invalid");
    assert.equal(sent.length, 0);
    await modal.locator("input[type=email]").press("Enter");
    await modal.locator("[role=alert]").waitFor();
    assert.equal(
      await modal.locator("input[type=email]").inputValue(),
      "tester@example.invalid",
    );

    await modal.locator("button[type=submit]").click();
    await modal.locator("[data-received]").waitFor();
    assert.match(await modal.innerText(), /отключены|disattivate|disabled/i);
    assert.equal(sent.length, 2);
    assert.deepEqual(sent[1], {
      email: "tester@example.invalid",
      locale: lang,
      need: "both",
      consent: true,
    });
    await c.keyboard.press("Escape");
    await modal.waitFor({ state: "detached" });
    assert(await button.evaluate((e) => document.activeElement === e));
    await c.close();
  }
  await a.goto(base + "/");
  await a.locator("header select").selectOption("it");
  await a.waitForURL(base + "/it/");
  await a.locator('header a[href="/login"]').click();
  await a.locator("#sign-in").waitFor();
  await a.keyboard.press("Escape");
  await a.locator("footer").scrollIntoViewIfNeeded();
  await a.screenshot({ path: "test-results/public-footer.png" });
  for (const path of ["/login", "/admin"]) {
    await a.goto(base + path);
    await a.locator("#sign-in").waitFor();
    assert.equal(
      await a.locator("meta[name=robots]").getAttribute("content"),
      "noindex",
    );
    assert.equal(await a.locator("link[rel=canonical]").count(), 0);
  }
  assert.deepEqual(errors, []);
  console.log("axe ran on all public URLs");
} finally {
  await browser?.close();
  server.close();
}
