// Isolated Chromium on the internal lab network, after the route has been withdrawn.
import { chromium } from "playwright";
import { lookup } from "node:dns/promises";
import assert from "node:assert/strict";

const { address } = await lookup("web", { family: 4 });
const origin = "https://localhost:8443";
const browser = await chromium.launch({
  executablePath: "/usr/bin/chromium",
  args: [
    "--no-sandbox",
    "--disable-dev-shm-usage",
    "--host-resolver-rules=MAP localhost " + address,
  ],
});
try {
  for (const [member, width] of [
    [1, 390],
    [2, 1366],
  ]) {
    const page = await browser.newPage({
      ignoreHTTPSErrors: true,
      locale: "ru-RU",
      viewport: { width, height: 844 },
    });
    page.setDefaultTimeout(13000);
    const errors = [];
    page.on("pageerror", (e) => errors.push(e.name));
    await page.goto(origin + "/login");
    await page.locator("#sign-in form button").first().click();
    await page
      .getByText("u" + member + "@example.invalid", { exact: true })
      .click();
    await page.locator("nav.primary").waitFor();
    if (member === 1) {
      const letters = page.locator("button.message");
      await letters.first().waitFor();
      assert.equal(await letters.count(), 2);
      for (const [token, line] of [
        ["Курьер", "Sono il corriere"],
        ["110", "Il lavoro costa"],
      ]) {
        await letters.filter({ hasText: token }).click();
        const detail = page.locator("article.letter");
        await detail.locator("h2").filter({ hasText: token }).waitFor();
        await detail.locator("details").last().locator("summary").click();
        await detail.locator("details p").filter({ hasText: line }).waitFor();
        await detail.locator("button.light").first().click();
      }
    } else {
      await page.locator("[data-empty]").waitFor();
      assert.equal(await page.locator("button.message").count(), 0);
    }
    assert.deepEqual(errors, []);
    await page.close();
  }
  console.log(
    "PASS inbox after rollback and restart, private detail and second member empty",
  );
} finally {
  await browser.close();
}
