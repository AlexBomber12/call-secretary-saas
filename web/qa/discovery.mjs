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
    if (home) {
      const text = await p.locator("main").innerText();
      assert.match(text, /ChatGPT/);
      assert.match(text, /отключены|disattivate|disabled/i);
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
