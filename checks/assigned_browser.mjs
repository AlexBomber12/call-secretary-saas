import { randomUUID } from "node:crypto";
import { chromium } from "playwright";
import { readFileSync } from "node:fs";
import assert from "node:assert/strict";
const { action, tokens, ids, managed } = JSON.parse(readFileSync(0, "utf8"));
const browser = await chromium.launch({
  executablePath: "/usr/bin/chromium",
  args: ["--no-sandbox", "--disable-dev-shm-usage"],
});
const origin = "https://hellofor.me";
const url = origin + "/api/v1/";
try {
  const page = await browser.newPage({
    ignoreHTTPSErrors: true,
    locale: "ru-RU",
  });
  const errors = [];
  page.on("pageerror", (e) => errors.push(e.name));
  page.setDefaultTimeout(12000);
  const login = async (index) => {
    await page.context().clearCookies();
    await page.context().addCookies([
      {
        url: origin,
        name: "__Host-cs",
        value: tokens[index],
        secure: true,
        httpOnly: true,
      },
    ]);
  };
  const submit = async (assignment, revision, action = "receive") =>
    (
      await page.request.post(url + "admin/pilot", {
        headers: { origin, "x-csrf": "1" },
        data: { action, assignment, revision },
      })
    ).status();
  if (action === "clock") {
    await login(3);
    const list = async (cursor = "") => {
      const result = await page.request.get(url + "calls", {
        headers: { "X-Cursor": cursor },
      });
      assert.equal(result.status(), 200);
      const rows = await result.json();
      assert(rows.every((row) => !("arrival" in row)));
      return rows;
    };
    const recent = await list();
    assert.equal(recent.length, 30);
    const older = await list(recent.at(-1).id);
    assert.equal(older.length, 2);
    const merged = [...recent, ...older];
    assert.equal(new Set(merged.map((row) => row.id)).size, 32);
    for (let n = 0; n < 31; n++)
      assert.equal(merged[n].summary, "synthetic-" + (31 - n));
    assert(Date.parse(recent[0].started) < Date.parse(recent[1].started));
    await login(1);
    assert.equal((await list()).length, 1);
    assert.deepEqual(await list(recent.at(-1).id), []);
  } else if (action === "read" || action === "reread") {
    if (managed && action === "reread") {
      await login(0);
      const postInvoice = async (path, data) =>
        page.request.post(url + "admin/" + path, {
          headers: { origin, "x-csrf": "1", "idempotency-key": randomUUID() },
          data,
        });
      const calls = await (
        await page.request.get(url + "admin/charges")
      ).json();
      const fees = await (
        await page.request.get(url + "admin/line-fees")
      ).json();
      const data = {
        id: calls[0].id,
        provider: "carrier",
        amount: 123,
        currency: "EUR",
        reference: "sample-line-01",
      };
      assert.equal((await postInvoice("charges/preview", data)).status(), 409);
      data.reference = "sample-call-02";
      const plan = await (await postInvoice("charges/preview", data)).json();
      assert.equal(
        (await postInvoice("charges", { ...data, proof: plan.proof })).status(),
        200,
      );
      assert.equal(
        (
          await postInvoice("line-fees/preview", {
            ...fees[0],
            period: "2025-09",
            reference: data.reference,
          })
        ).status(),
        409,
      );
      assert.equal(
        (
          await postInvoice("charges/preview", { ...data, provider: "openai" })
        ).status(),
        200,
      );
    }
    const messages = [];
    for (const i of [1, 2, 3, 4, 0]) {
      await login(i);
      if (managed && i === 1 && action === "read") {
        const totals = await (await page.request.get(url + "costs")).json();
        assert.equal(totals.live_usd, 8334);
        assert.equal(totals.astra_usd, 1520);
        assert.equal(totals.unpriced, 0);
        assert.equal(totals.reserved_eur, 143500);
        assert.equal(totals.invoiced, 0);
        await page.goto(origin);
        await page.locator(".account").click();
        await page.locator("[data-page='13']").click();
        await page.locator("[data-estimate]").waitFor();
        assert.match(
          await page.locator("[data-estimate]").innerText(),
          /0,009854/,
        );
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
              "member-" + width,
              (await page.screenshot({ fullPage: true })).toString("base64"),
            );
        }
      }
      const items = await (await page.request.get(url + "calls")).json();
      assert.equal(
        items.length,
        i === 1 || i === 2 || (action === "reread" && i === 3) ? 1 : 0,
      );
      if (items.length) {
        const { id, summary } = items[0];
        assert(
          summary.includes(
            i === 1 ? "Курьер" : i === 2 ? "велосипед" : "библиотек",
          ),
        );
        messages.push(id);
      }
    }
    for (let i = 0; i < tokens.length; i++) {
      await login(i);
      for (const [j, id] of messages.entries()) {
        const code = (await page.request.get(url + "calls/" + id)).status();
        assert(i === j + 1 ? code === 200 : [403, 404].includes(code));
      }
    }
  } else {
    await login(1);
    assert.equal(await submit(ids[0], 0), 401);
    await login(0);
    const start = action === "start";
    if (action === "1") {
      const state = await (await page.request.get(url + "admin/pilot")).json();
      assert.equal(state.routes[0].status, "unknown");
      assert.equal(state.routes[0].assigned, false);
      assert.equal(state.routes[1].status, "unknown");
      assert.equal(state.routes[1].requested, true);
      assert.equal(state.routes[1].conflict, true);
      assert.equal(state.routes[1].assigned, false);
      assert.equal(await submit(ids[0], 2), 409);
    }
    if (start) {
      assert.equal(await submit(undefined, 0), 422);
      assert.equal(
        await submit("733685c4-b5ac-4ee7-8585-3ac09d81c3b0", 0),
        409,
      );
    }
    await page.goto(origin + "/pilot");
    const radios = page.getByRole("radio");
    await radios.first().waitFor();
    assert.equal(await radios.count(), 2);
    for (const i of start ? [0, 1] : [Number(action)]) {
      await radios.nth(i).focus();
      await page.keyboard.press("Space");
      await page
        .locator("section strong")
        .filter({ hasText: i === 0 ? "alba_desk" : "bravo_desk" })
        .waitFor();
      const button = (name) => page.getByRole("button", { name, exact: true });
      if (action === "1")
        await page.getByText("Проверьте оператора", { exact: false }).waitFor();
      const primary = button(
        start ? "Включить входящие" : "Отключить входящие",
      );
      if (start && i === 1) {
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
      await primary.click();
      assert(await radios.first().isDisabled());
      const post = page.waitForResponse(
        (r) =>
          r.request().method() === "POST" && r.url() === url + "admin/pilot",
      );
      await button("Подтвердить").click();
      const res = await post;
      assert.equal(res.status(), 200);
      assert.equal(res.request().postDataJSON().assignment, ids[i]);
      assert.equal(
        await submit(ids[i], start ? 0 : 1, start ? "receive" : "rollback"),
        409,
      );
      await button(
        start ? "Отключить входящие" : "Включить входящие",
      ).waitFor();
    }
  }
  assert.deepEqual(errors, []);
} finally {
  await browser.close();
}
