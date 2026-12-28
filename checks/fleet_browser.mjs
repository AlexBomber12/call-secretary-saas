import { chromium } from "playwright";
import { readFileSync } from "node:fs";
import { randomUUID } from "node:crypto";
import assert from "node:assert/strict";
const { action, tokens, ids } = JSON.parse(readFileSync(0, "utf8"));
const browser = await chromium.launch({
  executablePath: "/usr/bin/chromium",
  args: ["--no-sandbox", "--disable-dev-shm-usage"],
});
const origin = "https://hellofor.me";
const url = origin + "/api/v1/admin/fleet";
try {
  const page = await browser.newPage({
    ignoreHTTPSErrors: true,
    locale: "ru-RU",
  });
  page.setDefaultTimeout(11000);
  const errors = [];
  page.on("pageerror", (e) => errors.push(e.name));
  async function login(i) {
    await page.context().clearCookies();
    await page.context().addCookies([
      {
        url: origin,
        name: "__Host-cs",
        value: tokens[i],
        secure: true,
        httpOnly: true,
      },
    ]);
  }
  const get = async () => {
    const res = await page.request.get(url);
    assert.equal(res.status(), 200);
    return await res.json();
  };
  const post = async (data, apply = false, code = 200, key = randomUUID()) => {
    const r = await page.request.post(url + (apply ? "" : "/preview"), {
      headers: { origin, "x-csrf": "1", "idempotency-key": key },
      data,
    });
    assert.equal(r.status(), code);
    if (code === 200) return await r.json();
  };
  const body = (revision, operation, extra = {}) => ({
    assignment: ids[0],
    revision,
    operation,
    ...extra,
  });
  async function change(data) {
    const { proof } = await post(data);
    const key = randomUUID();
    await post({ ...data, proof }, true, 200, key);
    await post({ ...data, proof }, true, 409, key);
    await post({ ...data, proof }, true, 409);

    for (let i = 0; i < 60; i++) {
      const r = (await get()).routes[0];
      if (r.editable && r.revision === data.revision + 1) return;
      await new Promise((r) => setTimeout(r, 150));
    }
    throw Error("not acknowledged");
  }
  const profile = {
    sip: "alba-next",
    live: "voice-next",
    report: "reports-next",
    connect: 1000,
    minute: 3000,
    second: 500,
    summary: 5000,
  };
  if (
    ["issue", "confirm1", "confirm2", "resumed", "stop", "busy-old"].includes(
      action,
    )
  ) {
    await login(3);
    const line = origin + "/api/v1/line";
    const memberPost = (name, data) =>
      page.request.post(line + "/" + name, {
        headers: { origin, "x-csrf": "1" },
        data,
      });
    if (action === "issue") {
      assert.equal(
        (await memberPost("confirm", { forwarded: false })).status(),
        409,
      );
      const issued = await memberPost("challenges", {});
      assert.equal(issued.status(), 200);
      process.stdout.write((await issued.json()).code);
    } else if (action === "confirm1" || action === "confirm2") {
      const forwarded = action === "confirm2";
      assert.equal(
        (await memberPost("confirm", { forwarded: !forwarded })).status(),
        409,
      );
      assert.equal((await memberPost("confirm", { forwarded })).status(), 200);
      assert.equal((await memberPost("confirm", { forwarded })).status(), 409);
      const state = await (await page.request.get(line)).json();
      assert.equal(state.state, forwarded ? "active" : "pending");
      assert(state.direct);
    } else if (action === "busy-old") {
      await login(0);
      await post(body(3, "release"), false, 409);
    } else {
      await login(0);
      const start = action === "resumed";
      const r = await page.request.post(origin + "/api/v1/admin/pilot", {
        headers: { origin, "x-csrf": "1" },
        data: {
          assignment: ids[0],
          revision: start ? 6 : 7,
          action: start ? "receive" : "rollback",
        },
      });
      assert.equal(r.status(), 200);
    }
  } else if (action === "fleet") {
    const fees = origin + "/api/v1/admin/line-fees";
    const submitFee = async (data, apply = false) =>
      page.request.post(fees + (apply ? "" : "/preview"), {
        headers: { origin, "x-csrf": "1", "idempotency-key": randomUUID() },
        data,
      });
    await login(1);
    assert.equal((await page.request.get(fees)).status(), 403);
    assert.equal(
      (await (await page.request.get(origin + "/api/v1/line")).json())
        .registration,
      "off",
    );
    assert.equal((await submitFee({}, true)).status(), 403);
    assert.equal((await page.request.get(url)).status(), 403);
    await post(body(0, "release"), false, 403);
    await login(0);
    const fleet = await get();
    assert.equal(fleet.routes.length, 2);
    assert(fleet.catalog.report.includes("after-boot"));
    assert(
      !/fixture0|sensitive|password|sk-|username/.test(JSON.stringify(fleet)),
    );
    for (const patch of [
      { sip: "bravo-next" },
      { live: "reports-next" },
      { report: "missing" },
      { minute: -1 },
      { connect: 999999 },
      { password: "no" },
      { second: 1.2 },
    ]) {
      await post(
        body(0, "configure", { profile: { ...profile, ...patch } }),
        false,
        422,
      );
    }
    const draft = body(0, "configure", { profile });
    const { proof, hold } = await post(draft);
    assert.equal(hold, 143500);
    await post(
      { ...draft, profile: { ...profile, minute: 5 }, proof },
      true,
      409,
    );
    assert.equal((await get()).routes[0].revision, 0);
    await page.goto(origin + "/admin");
    const capture = async (label) => {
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
            label + width,
            (await page.screenshot({ fullPage: true })).toString("base64"),
          );
      }
    };
    await page.locator('[data-panel="charges"]').click();
    const fee = page.locator("[data-line-fee]");
    const lineId = await fee.locator("select").inputValue();
    const row = {
      line: lineId,
      period: "2025-11",
      amount: 1000000,
      reference: "sample-line-01",
      currency: "EUR",
    };
    assert.equal(
      (await submitFee({ ...row, period: "2025-13" })).status(),
      422,
    );
    assert.equal((await submitFee({ ...row, amount: -1 })).status(), 422);
    const plan = await (await submitFee(row)).json();
    assert.equal(
      (
        await submitFee({ ...row, amount: 0, proof: plan.proof }, true)
      ).status(),
      409,
    );
    await fee.locator("[name=period]").fill(row.period);
    await fee.locator("[name=amount]").fill("1,00");
    await fee.locator("[name=reference]").fill(row.reference);
    await fee.locator("[data-review]").click();
    await fee.locator("[data-record]").waitFor();
    await capture("fees-");
    page.once("dialog", (dialog) => dialog.accept());
    await fee.locator("[data-record]").click();
    await page.locator("[data-receipt='2025-11']").waitFor();
    assert.equal(
      (await submitFee({ ...row, reference: "other-reference" })).status(),
      409,
    );
    assert.equal(
      (await submitFee({ ...row, period: "2025-10" })).status(),
      409,
    );
    const waived = {
      ...row,
      period: "2025-10",
      amount: 0,
      reference: "sample-line-02",
    };
    const waiver = await (await submitFee(waived)).json();
    assert.equal(
      (await submitFee({ ...waived, proof: waiver.proof }, true)).status(),
      200,
    );
    const rows = await (await page.request.get(fees)).json();
    assert.deepEqual(
      rows.map((x) => x.amount),
      [1000000, 0],
    );
    assert(!JSON.stringify(rows).includes(row.reference));
    await page.locator('[data-panel="numbers"]').click();
    await page.locator('a.pilot-link[href="/pilot"]').waitFor();
    assert.equal(
      await page.getByText("Номер назначен", { exact: true }).count(),
      2,
    );
    assert.equal(await page.locator("[data-registration=off]").count(), 2);
    await capture("admin-");
    await page.locator('a.pilot-link[href="/pilot"]').click();
    await page.waitForURL(origin + "/pilot");
    const button = (name) => page.getByRole("button", { name, exact: true });
    await button("Настроить линию").click();
    const form = page.locator("[data-fleet]");
    await form.getByLabel("SIP-аккаунт").waitFor();
    await form.getByText("OpenAI Standard", { exact: true }).waitFor();
    assert.equal(await form.locator("input[name=connect]").inputValue(), "0.2");
    assert.equal(await form.getByText("При установке").count(), 0);
    await form.locator("input[name=connect]").fill("0.0000001");
    assert.equal(await form.locator("input[name=connect]:invalid").count(), 1);
    await form.locator("input[name=connect]").fill("0,20");
    await capture("form-");
    await form.getByLabel("SIP-аккаунт").selectOption("alba-next");
    await form.getByLabel("Голос · GPT Live 1.2").selectOption("voice-next");
    await form.getByLabel("Отчёт · Astra").selectOption("reports-next");
    for (const k of ["connect", "minute", "second", "summary"])
      await form
        .locator('input[name="' + k + '"]')
        .fill(String(profile[k] / 1000000).replace(".", ","));
    await button("Проверить изменения").focus();
    await page.keyboard.press("Enter");
    await button("Применить изменения").waitFor();
    await capture("");
    await button("Применить изменения").click();
    await page.getByText("Изменения сохранены", { exact: false }).waitFor();
    const state = (await get()).routes[0];
    assert.equal(state.revision, 1);
    assert.deepEqual(state.profile, profile);
    await post({ ...draft, proof }, true, 409);
  } else {
    await login(0);
    if (action === "retire") {
      await post(
        body(8, "retire", { kind: "sip", handle: "bravo-next" }),
        false,
        422,
      );
      await change(body(8, "retire", { kind: "openai", handle: "voice-next" }));
      assert(!(await get()).catalog.live.includes("voice-next"));
      await post(body(9, "restore", { version: 1 }), false, 422);
      await post(body(9, "configure", { profile }), false, 422);
    } else if (action === "busy") {
      await post(body(2, "release"), false, 409);
      await post(body(2, "restore", { version: 0 }), false, 409);
    } else {
      const data = await get();
      const member = data.members.find(
        (m) => m.email === "m2@example.invalid",
      ).id;
      await post(
        body(3, "retire", { kind: "openai", handle: "voice-next" }),
        false,
        409,
      );
      await change(body(3, "restore", { version: 0 }));
      assert.equal((await get()).routes[0].profile.sip, "default");
      await change(body(4, "release"));
      await post(body(5, "assign", { member, cleared: false }), false, 422);
      await post(
        body(5, "assign", {
          member: data.members.find((m) => m.email === "m1@example.invalid").id,
          cleared: true,
        }),
        false,
        409,
      );
      await change(body(5, "assign", { member, cleared: true }));
      assert.equal((await get()).routes[0].member, member);
      assert.equal((await get()).routes[1].revision, 2);
    }
  }
  assert.deepEqual(errors, []);
} finally {
  await browser.close();
}
