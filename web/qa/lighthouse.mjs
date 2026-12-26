import lighthouse from "lighthouse";
import { launch } from "chrome-launcher";
import { chromium } from "@playwright/test";
import { local } from "./local.mjs";
import { writeFileSync, mkdirSync } from "node:fs";
const site = await local();
let chrome;
try {
  chrome = await launch({
    chromePath: process.env.BROWSER_PATH || chromium.executablePath(),
    chromeFlags: ["--headless", "--disable-background-networking"],
  });
  mkdirSync("test-results", { recursive: true });
  for (const lang of ["ru", "it", "en"]) {
    const url = site.url + (lang === "ru" ? "/" : "/" + lang + "/");
    const { lhr, report } = await lighthouse(url, {
      port: chrome.port,
      output: "html",
      logLevel: "error",
      onlyCategories: ["performance", "accessibility", "best-practices", "seo"],
    });
    if (lhr.runtimeError) throw Error(lhr.runtimeError.message);
    writeFileSync("test-results/lighthouse-" + lang + ".html", report);
    console.log(
      lang,
      Object.fromEntries(
        Object.entries(lhr.categories).map(([id, c]) => [id, c.score]),
      ),
      Object.values(lhr.audits)
        .filter((a) => a.score === 0)
        .map((a) => a.id),
    );
    if (
      lhr.categories.seo.score !== 1 ||
      lhr.categories.accessibility.score !== 1
    )
      process.exitCode = 1;
  }
} finally {
  await chrome?.kill();
  site.close();
}
