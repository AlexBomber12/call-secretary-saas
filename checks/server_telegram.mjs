import { chromium } from "playwright";
import { readFileSync } from "node:fs";
import assert from "node:assert/strict";
const { cookie, action, code, full } = JSON.parse(readFileSync(0, "utf8"));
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
  page.setDefaultTimeout(9000);
  const errors = [];
  page.on("pageerror", (e) => errors.push(e.name));
  await page.context().addCookies([
    {
      url: origin,
      name: "__Host-cs",
      value: cookie,
      secure: true,
      httpOnly: true,
    },
  ]);
  const api = origin + "/api/v1/telegram/";
  const headers = { origin, "x-csrf": "1" };
  const post = (path, data) => page.request.post(api + path, { data, headers });
  if (action === "settle") {
    const endpoint = origin + "/api/v1/admin/charges";
    const list = async () => await (await page.request.get(endpoint)).json();
    const [item] = await list();
    const apply = async (data, preview = false) =>
      page.request.post(endpoint + (preview ? "/preview" : ""), {
        data,
        headers: { ...headers, "idempotency-key": crypto.randomUUID() },
      });
    for (const [provider, amount, budget] of [
      ["openai", 12000, 90000],
      ["carrier", 8000, 20000],
    ]) {
      const body = {
        id: item.id,
        provider,
        amount,
        reference: "test-charge-" + provider,
        currency: "EUR",
      };
      const before = await list();
      const plan = await (await apply(body, true)).json();
      assert.equal(plan.budget, budget);
      assert.deepEqual(await list(), before);
      const data = { ...body, proof: plan.proof };
      assert.equal(
        (await apply({ ...data, amount: amount + 1 })).status(),
        409,
      );
      const written = await apply(data);
      assert.equal(written.status(), 200);
      assert.equal((await written.json()).budget, budget);
      assert.equal((await apply(data)).status(), 409);
      assert.equal(
        (await list()).find((row) => row.id === item.id).budget,
        budget,
      );
    }
  } else if (action === "foreign") {
    assert.equal((await post("confirm", { code, full: true })).status(), 409);
    assert.equal((await post("update", {})).status(), 404);
  } else {
    await page.goto(origin);
    await page.locator("[popovertarget=account-panel]").click();
    await page.locator('[data-page="13"]').click();
    const box = page.locator("[data-bot]");
    await box.waitFor();
    const click = (key) => box.locator("[data-" + key + "]").click();
    if (action === "begin") {
      assert.equal((await page.request.post(api + "link")).status(), 403);
      await box.locator("[data-pair]").focus();
      await page.keyboard.press("Enter");
      const href = await box.locator("a").getAttribute("href");
      assert.match(href, /^https:\/\/t\.me\/DemoSaaSBot\?start=[\w-]{43}$/);
      console.log("start " + href.split("=")[1]);
    } else if (action === "finish") {
      const input = box.locator("input[inputmode=numeric]");
      await input.fill(code === "000000" ? "000001" : "000000");
      await click("confirm");
      await box.getByRole("alert").waitFor();
      await input.fill(code);
      assert.equal(
        await box.locator("input[type=checkbox]").isChecked(),
        false,
      );
      if (full) await box.locator("input[type=checkbox]").check();
      await click("confirm");
      await box.locator("[data-test]").waitFor();
      if (!full) {
        await click("test");
        await box.getByText("Тест отправлен.", { exact: true }).waitFor();
        assert.equal((await post("test", {})).status(), 429);
      }
      assert.equal((await post("confirm", { code, full: true })).status(), 409);
      const state = await (await page.request.get(api + "status")).json();
      assert(state.linked && state.full === full && !("chat" in state));
    } else if (action === "test") {
      await click("test");
      await box.getByText("Тест отправлен.", { exact: true }).waitFor();
    } else if (action === "disconnect") {
      await click("disconnect");
      await box.locator("[data-pair]").waitFor();
    } else if (action === "unknown") {
      await box.getByText(/не подтвердил/).waitFor();
    }
    if (action === "begin" || action === "finish" || action === "unknown") {
      for (const width of [320, 390, 768, 1366, 1440, 1920]) {
        await page.setViewportSize({ width, height: 844 });
        await page.evaluate(() => document.fonts.ready);
        assert(
          await page.evaluate(
            () => document.documentElement.scrollWidth <= innerWidth,
          ),
        );
        if ([390, 1366].includes(width)) {
          await box.evaluate((el) => el.scrollIntoView({ block: "center" }));
          if (action === "begin")
            assert.equal(
              await box.locator("input[inputmode=numeric]").inputValue(),
              "",
            );
          console.log(
            action + width + " " + (await page.screenshot()).toString("base64"),
          );
        }
      }
    }
  }
  assert.deepEqual(errors, []);
} finally {
  await browser.close();
}
