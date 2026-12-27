import { chromium } from "playwright";
import { readFileSync } from "node:fs";
import assert from "node:assert/strict";
const { action, cookie, other, continuous } = JSON.parse(
  readFileSync(0, "utf8"),
);
const browser = await chromium.launch({
  executablePath: "/usr/bin/chromium",
  args: ["--no-sandbox", "--disable-dev-shm-usage"],
});
const origin = "https://hellofor.me";
try {
  const page = await browser.newPage({
    ignoreHTTPSErrors: true,
    locale: "ru-RU",
  });
  page.setDefaultTimeout(11000);
  const errors = [];
  page.on("pageerror", (e) => errors.push(e.name));
  const login = async (value) =>
    page
      .context()
      .addCookies([
        { url: origin, name: "__Host-cs", value, secure: true, httpOnly: true },
      ]);
  const api = origin + "/api/v1/";
  const button = (name) => page.getByRole("button", { name, exact: true });
  const submit = (action, revision) =>
    page.request.post(api + "admin/pilot", {
      headers: { origin, "x-csrf": "1" },
      data: { action, revision },
    });
  if (action === "read") {
    await login(other);
    await page.goto(origin);
    // This subscriber already has an assigned line. There must be no pending claim.
    assert.equal(
      (await (await page.request.get(api + "me")).json()).pending,
      false,
    );
    await page.locator("nav.primary").waitFor();
    const messages = page.locator("button.message");
    await messages.first().waitFor();
    assert.equal(await messages.count(), 2);
    const items = await (await page.request.get(api + "calls")).json();
    assert.equal(items.length, 2);
    for (const item of items) {
      const detail = await (
        await page.request.get(api + "calls/" + item.id)
      ).json();
      assert(detail.transcript.length && detail.summary === item.summary);
      await messages.filter({ hasText: item.summary.slice(0, 14) }).click();
      const card = page.locator("article.letter");
      await card.locator("h2").waitFor();
      await card.locator("details").last().locator("summary").click();
      // Caller identity can be a separate closed disclosure above the transcript.
      const speech = card.locator("details").last().locator("p");
      await speech.first().waitFor();
      const rendered = (await speech.allTextContents()).map((line) =>
        line.trim(),
      );
      assert(
        rendered.length === detail.transcript.length &&
          rendered.every(
            (line, index) => line === detail.transcript[index].trim(),
          ),
      );
      await card.locator("button.light").first().click();
    }
    await login(cookie);
    for (const { id } of items)
      assert(
        [403, 404].includes(
          (await page.request.get(api + "calls/" + id)).status(),
        ),
      );
    assert.deepEqual(await (await page.request.get(api + "calls")).json(), []);
  } else {
    if (action === "receive") {
      assert.equal((await submit("receive", 0)).status(), 401);
      await login(other);
      assert.equal((await submit("receive", 0)).status(), 401);
    }
    await login(cookie);
    const start = action === "receive";
    if (start) {
      await page.goto(origin + "/admin");
      await page.locator("[data-panel=asterisk]").click();
      await page.locator('a[href="/pilot"]').waitFor();
      for (const width of [320, 390, 768, 1366, 1440, 1920]) {
        await page.setViewportSize({ width, height: 844 });
        await page.evaluate(() => document.fonts.ready);
        assert(
          await page.evaluate(
            () => document.documentElement.scrollWidth <= innerWidth,
          ),
        );
        if ([390, 1366].includes(width))
          console.log(
            "admin" + width,
            (await page.screenshot({ fullPage: true })).toString("base64"),
          );
      }
      await page.locator('a[href="/pilot"]').click();
    } else await page.goto(origin + "/pilot");
    if (start) {
      assert.equal((await submit("start", 0)).status(), 422);
      assert.equal((await submit("receive", 8)).status(), 409);
      assert.equal(
        (
          await page.request.post(api + "admin/pilot", {
            headers: { origin },
            data: { action, revision: 0 },
          })
        ).status(),
        403,
      );
    }
    const main = button(start ? "Включить входящие" : "Отключить входящие");
    await main.waitFor();
    if (continuous) {
      await page
        .getByText(
          start
            ? /Мой Telegram · только уведомление/
            : /Мой Telegram · полный отчёт/,
        )
        .waitFor();
      await page
        .getByText("Ehiweb · постоянный режим", { exact: true })
        .waitFor();
      assert.equal(
        (await (await page.request.get(api + "admin/pilot")).json()).continuous,
        true,
      );
    }
    if (start) {
      for (const width of [320, 390, 768, 1366, 1440, 1920]) {
        await page.setViewportSize({ width, height: 844 });
        await page.evaluate(() => document.fonts.ready);
        assert(
          await page.evaluate(
            () => document.documentElement.scrollWidth <= innerWidth,
          ),
        );
        if ([390, 1366].includes(width))
          console.log(
            width,
            (await page.screenshot({ fullPage: true })).toString("base64"),
          );
      }
    }
    await main.focus();
    await page.keyboard.press("Enter");
    await button("Отмена").click();
    await main.click();
    const done = page.waitForResponse(
      (r) => r.request().method() === "POST" && r.url() === api + "admin/pilot",
    );
    await button("Подтвердить").click();
    assert.equal((await done).status(), 200);
    assert.equal((await submit(action, start ? 0 : 1)).status(), 409);
  }
  assert.deepEqual(errors, []);
} finally {
  await browser.close();
}
