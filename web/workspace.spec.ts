import { test, expect, type Page } from "@playwright/test";

const time = "2026-03-20T09:00:00Z";
const base = "http://127.0.0.1:4173";
async function fixture(page: Page, admin: boolean, chat?: { active: boolean }) {
  const writes: unknown[] = [];
  const tasks = ["draft", "cancelled"].map((state, i) => ({
    id: "t" + i,
    created: time,
    state,
    version: 4,
    destination: "700",
    title: i ? "Уточнить время доставки" : "Перенести визит мастера на пятницу",
  }));
  const call = {
    id: "c",
    started: time,
    summary: "Серджо просит подтвердить визит во вторник.",
    outcome: "complete",
  };
  const data: Record<string, unknown> = {
    me: { admin, workspace: !admin, pending: false },
    costs: null,
    "oauth/request": null,
    mcp: { active: false },
    tasks,
    line: { did: "+3906000001", state: "active" },
    assistant: {
      name: "Lea",
      voice: "marin",
      enabled: true,
      days: 10,
      greeting: "Buongiorno",
      language: "it",
      summary: "ru",
    },
    calls: [
      call,
      {
        ...call,
        id: "d",
        summary: "Курьер оставил посылку у соседей.",
        outcome: "partial",
      },
    ],
    "calls/c": { ...call, transcript: ["Martedì alle nove?"] },
    "admin/members": [
      { email: "demo@example.invalid", disabled: false, version: 1 },
    ],
    "admin/blocked-sessions": [],
    "admin/health": { active: 0, blocked: 0, failures: 1, uncertain: 0 },
    "admin/usage": { spent: 650000, held: 1000 },
    "admin/mail": {
      provider: "proton",
      slot: "A",
      version: 1,
      sender: "service@example.invalid",
      accepted: 0,
      unknown: 0,
      blocked: 0,
      rejected: 0,
    },
    "admin/lines": [
      {
        did: "+3906000001",
        id: "l",
        ingress: "demo1",
        state: "quarantine",
        ver: 4,
      },
      {
        did: "+3906000002",
        id: "q",
        ingress: "demo2",
        state: "quarantine",
        ver: 5,
      },
    ],
    "admin/integrations": [{ provider: "OpenAI", mode: "synthetic" }],
    "admin/audit": [{ created: time, action: "preview" }],
    "admin/sip": [],
    "admin/invitations": [],
    "admin/charges": [
      {
        id: "a5f4e3bf-47af-4240-8d16-0b6557000001",
        state: "closed",
        started: time,
        rate: "incoming-sample",
        currency: "EUR",
        live_usd: 50000,
        astra_usd: null,
        unpriced: 1,
        active_ms: 60000,
        reserved_eur: 200000,
        estimate: 200000,
        input: 0,
        output: 0,
        receipts: 1,
        invoiced: 0,
        openai: 0,
        carrier: 0,
        budget: 200000,
      },
    ],
    "admin/config": [],
    "admin/vault": [],
  };
  await page.route("**/api/v1/**", async (r) => {
    const req = r.request(),
      path = new URL(req.url()).pathname.slice(8);
    if (req.method() !== "GET") {
      writes.push([req.method(), path, req.postDataJSON()]);
      if (path === "admin/charges/preview")
        return r.fulfill({
          json: {
            invoiced: req.postDataJSON().amount,
            budget: 200000,
            proof: "sample-proof",
          },
        });
      if (path === "tasks/t0/confirm")
        Object.assign(tasks[0], {
          state: "completed",
          version: 6,
          result: "Venerdì alle dieci.",
        });
      if (path === "tasks/t0/cancel") tasks[0].state = "cancelled";
      return r.fulfill({ json: {} });
    }
    if (chat && path === "tasks")
      Object.assign(tasks[0], {
        destination: "+15145550123",
        chat_required: true,
        subscribed: chat.active,
      });
    if (admin && ["calls", "tasks", "assistant"].includes(path))
      writes.push(path);
    return r.fulfill({
      body: JSON.stringify(data[path] ?? null),
      contentType: "application/json",
    });
  });
  await page.goto(base);
  return writes;
}
async function fits(page: Page) {
  expect(
    await page.evaluate(() => document.documentElement.scrollWidth),
  ).toBeLessThanOrEqual(page.viewportSize()!.width);
}
test("grant delegation requires a separate explicit opt-in", async ({
  page,
}) => {
  const writes = await fixture(page, false);
  const policy = {
    revision: "r1",
    generation: "g1",
    permissions: [],
    enabled: false,
    countries: [],
    daily_calls: 3,
    daily_micro_eur: 10000,
    used_calls: 0,
    used_micro_eur: 0,
  };
  await page.route("**/api/v1/mcp", (r) =>
    r.fulfill({ json: { active: true, expires: time, subscribed: false } }),
  );
  await page.route("**/api/v1/mcp/delegation", async (r) => {
    if (r.request().method() === "POST") {
      const body = r.request().postDataJSON();
      writes.push(body);
      Object.assign(policy, body, { revision: "r2" });
    }
    await r.fulfill({ json: policy });
  });
  await page.setViewportSize({ width: 360, height: 820 });
  await page.reload();
  await page.locator(".account").click();
  await page.getByRole("button", { name: "Настройки", exact: true }).click();
  const toggle = page.getByTestId("delegate");
  await expect(toggle).not.toBeChecked();
  await toggle.check();
  const save = page.getByTestId("save-delegation");
  await expect(save).toBeDisabled();
  await page.getByLabel("Италия", { exact: false }).check();
  await expect(save).toBeDisabled();
  await page.getByTestId("trusted-number").fill("+390200000000");
  await page.getByTestId("trusted-question").fill("Когда открытие?");
  await page.getByTestId("daily-calls").fill("2");
  await page.getByTestId("daily-eur").fill("0.025");
  await fits(page);
  expect(writes).toEqual([]);
  await save.click();
  await expect
    .poll(() => writes)
    .toEqual([
      {
        revision: "r1",
        enabled: true,
        countries: ["IT"],
        permissions: [{ number: "+390200000000", question: "Когда открытие?" }],
        daily_calls: 2,
        daily_micro_eur: 25000,
      },
    ]);
  await expect(page.getByTestId("delegation-status")).toContainText("Включено");
  await page
    .getByTestId("trusted-question")
    .fill("Забронируй на 16:00 без оплаты");
  const booking = page.locator("label.reserve input");
  await booking.check();
  await page.getByTestId("trusted-number").fill("+390200000001");
  await expect(booking).not.toBeChecked();
  await booking.check();
  await save.click();
  await expect.poll(() => writes.length).toBe(2);
  expect(writes[1]).toMatchObject({
    permissions: [
      {
        number: "+390200000001",
        question: "Забронируй на 16:00 без оплаты",
        booking: true,
      },
    ],
  });
  await toggle.uncheck();
  await save.click();
  await expect.poll(() => writes.length).toBe(3);
  expect(writes[2]).toMatchObject({
    revision: "r2",
    generation: "g1",
    enabled: false,
    countries: [],
  });
});
test("chat subscription enables owner review without a reload", async ({
  page,
}) => {
  const chat = { active: false };
  const writes = await fixture(page, false, chat);
  await page.getByRole("button", { name: "Поручения", exact: true }).click();
  const confirm = page.getByRole("button", { name: "Проверить звонок" });
  await expect(confirm).toBeDisabled();
  const input = page.locator("input[maxlength='500']");
  await input.fill("Тест");
  chat.active = true;
  await expect(confirm).toBeEnabled();
  await expect(input).toBeFocused();
  await expect(input).toHaveValue("Тест");
  expect(writes).toEqual([]);
});
for (const width of [360, 1280]) {
  test("personal workspace " + width, async ({ page }) => {
    await page.setViewportSize({ width, height: 820 });
    const writes = await fixture(page, false);
    await expect(
      page.locator("article small[data-line-state=active]"),
    ).toHaveText("Номер · Активен");
    await expect(page.locator("[data-page='14']")).toHaveCount(0);
    await page.locator(".attention").click();
    await expect(page.locator("[data-task=draft]")).toHaveCount(1);
    await expect(page.locator("[data-task=cancelled]")).toHaveCount(0);
    await page.locator("[data-page='12']").click();
    await page.locator(".message").first().click();
    await page.locator("details summary").click();
    await expect(page.getByText("Martedì alle nove?")).toBeVisible();
    await fits(page);
    await page.getByRole("button", { name: "Поручения", exact: true }).click();
    await expect(page.locator("[data-task]")).toHaveCount(2);
    await expect(page.locator("[data-task=cancelled] button")).toHaveCount(0);
    for (const locale of ["it", "en", "ru"]) {
      await page.locator("header select").selectOption(locale);
      await fits(page);
      await expect(page.locator("[data-panel]")).toHaveCount(0);
    }
    await page.locator('[data-filter="draft"]').click();
    await expect(page.locator("[data-task]")).toHaveCount(1);
    page.once("dialog", (d) => d.dismiss());
    await page.locator("[data-task] button.light").click();
    expect(writes).toEqual([]);
    page.once("dialog", (d) => d.accept());
    await page.locator("[data-task] button.light").click();
    await expect(page.locator("[data-task]")).toHaveCount(0);
    expect(writes).toEqual([["POST", "tasks/t0/cancel", { version: 4 }]]);
    await page.locator(".account").click();
    await page.getByRole("button", { name: "Настройки", exact: true }).click();
    await expect(page.locator("[data-mcp=consent]")).toBeVisible();
    await expect(page.getByText(/по стране и региону/)).toBeVisible();
    const fallback = page.getByLabel("Резервный язык разговора");
    const report = page.getByLabel("Язык сводки");
    await expect(fallback).toHaveValue("it");
    await fallback.selectOption("en");
    await expect(report).toHaveValue("ru");
    for (const locale of ["it", "en", "ru"]) {
      await page.locator("header select").selectOption(locale);
      await fits(page);
    }
    await fits(page);
  });
  test("outbound approval " + width, async ({ page }) => {
    await page.setViewportSize({ width, height: 820 });
    const writes = await fixture(page, false);
    await page.getByRole("button", { name: "Поручения", exact: true }).click();
    const approve = page.getByRole("button", { name: "Позвонить на 700" });
    page.once("dialog", (d) => d.dismiss());
    await approve.click({ timeout: 3000 });
    expect(writes).toEqual([]);
    page.once("dialog", async (d) => {
      expect(d.message()).toContain("Перенести визит мастера на пятницу");
      expect(d.message()).toContain("700");
      await d.accept();
    });
    await approve.click();
    await expect(page.locator("[data-task=completed]")).toContainText(
      "Venerdì alle dieci.",
    );
    await expect(approve).toHaveCount(0);
    expect(writes).toEqual([
      ["POST", "tasks/t0/confirm", { version: 4, destination: "700" }],
    ]);
    await fits(page);
  });
  test("numbered draft " + width, async ({ page }) => {
    await page.setViewportSize({ width, height: 820 });
    const writes = await fixture(page, false);
    await page.getByRole("button", { name: "Поручения", exact: true }).click();
    const number = page.getByLabel("Номер назначения");
    const save = page.getByRole("button", { name: "Сохранить черновик" });
    await number.fill("+15145550123@host");
    await page
      .getByLabel("Что спросить у собеседника?")
      .fill("Когда открытие?");
    await save.click();
    expect(writes).toEqual([]);
    await number.fill("+15145550123");
    await save.click();
    await expect
      .poll(() => writes)
      .toEqual([
        [
          "POST",
          "tasks",
          {
            title: "Когда открытие?",
            destination: "+15145550123",
            idempotency_key: expect.any(String),
          },
        ],
      ]);
    await fits(page);
  });
  test("operator workspace " + width, async ({ page }) => {
    await page.setViewportSize({ width, height: 820 });
    const writes = await fixture(page, true);
    await expect(page.locator("[data-panel]")).toHaveCount(7);
    for (const locale of ["ru", "it", "en"]) {
      await page.locator("header select").selectOption(locale);
      for (const panel of [
        "access",
        "numbers",
        "integrations",
        "asterisk",
        "mail",
        "charges",
        "audit",
      ]) {
        const button = page.locator('[data-panel="' + panel + '"]');
        await button.click();
        await expect(button).toHaveAttribute("aria-pressed", "true");
        await fits(page);
        await expect(page.locator(".message,[data-task],video")).toHaveCount(0);
      }
    }
    expect(writes).toEqual([]);
  });
}

test("operator separates reservations, incomplete usage and euro invoice drafts", async ({
  page,
}) => {
  const writes = await fixture(page, true);
  await page.locator("header select").selectOption("ru");
  await expect(page.locator("[data-admission]")).toContainText(
    "Внутренний учёт",
  );
  await page.locator("[data-panel=charges]").click();
  await expect(page.locator("[data-incomplete]")).toContainText("1");
  await expect(page.locator("[data-estimate] strong")).not.toContainText("$");
  await expect(page.locator("[data-estimate]")).toContainText("Astra · —");
  await page.locator("[data-invoice=reference]").fill("sample-invoice");
  const field = page.locator("[data-invoice=amount]");
  await field.fill("0.0000001");
  await expect(page.locator("[data-invoice=preview]")).toBeDisabled();
  await field.fill("0,000405");
  await page.locator("[data-invoice=preview]").click();
  await expect.poll(() => writes.length).toBe(1);
  expect(writes[0]).toEqual([
    "POST",
    "admin/charges/preview",
    expect.objectContaining({ amount: 405, currency: "EUR" }),
  ]);
  await page.locator("[data-invoice=apply]").waitFor();
  await field.fill("0.000406");
  await expect(page.locator("[data-invoice=apply]")).toHaveCount(0);
});

test("line clearance belongs to one number and expires on refresh", async ({
  page,
}) => {
  const writes = await fixture(page, true);
  await page.locator("[data-panel=numbers]").click();
  const first = page.locator("[data-line=l]"),
    second = page.locator("[data-line=q]");
  await first.getByRole("checkbox").check();
  await first.getByRole("textbox").fill("First");
  await second.getByRole("textbox").fill("Second");
  const release = (row: typeof first) =>
    row.getByRole("button", { name: "Вернуть в пул" });
  await expect(release(first)).toBeEnabled();
  await expect(release(second)).toBeDisabled();
  await page.locator(".reload").click();
  await expect(first.getByRole("checkbox")).not.toBeChecked();
  await expect(release(first)).toBeDisabled();
  await second.getByRole("checkbox").check();
  await second.getByRole("textbox").fill("Verified");
  page.once("dialog", (d) => d.accept());
  await release(second).click();
  await expect
    .poll(() => writes)
    .toEqual([
      [
        "POST",
        "admin/lines/q/transition",
        { state: "available", ver: 5, cancelled: true, reason: "Verified" },
      ],
    ]);
});

test("follow up never imports an untrusted destination or starts a call", async ({
  page,
}) => {
  const writes = await fixture(page, false);
  await page.getByText("Серджо просит подтвердить визит во вторник.").click();
  await page.getByTestId("follow-up").click();
  const form = page.locator("form:has(input[type=tel])");
  await expect(form.locator("input[type=tel]")).toHaveValue("");
  await expect(form.locator("input:not([type])")).toHaveValue("");
  expect(writes).toEqual([]);
  await form.locator("input[type=tel]").fill("+15145550123");
  await form.locator("input:not([type])").fill("Уточнить время визита");
  await form.locator("button").click();
  await expect.poll(() => writes.length).toBe(1);
  expect(writes).toEqual([
    [
      "POST",
      "tasks",
      {
        title: "Уточнить время визита",
        destination: "+15145550123",
        source_call: "c",
        idempotency_key: expect.any(String),
      },
    ],
  ]);
});

test("Milano inbox distinguishes outage, empty, retry and linked detail", async ({
  page,
}) => {
  await fixture(page, false);
  await page.locator(".message").first().waitFor();
  await page.route("**/api/v1/calls", (r) =>
    r.fulfill({ status: 503, json: {} }),
  );
  await page.reload();
  await expect(page.locator("[data-inbox-error]")).toBeVisible();
  await expect(page.locator("[data-empty],.message")).toHaveCount(0);
  await page.route("**/api/v1/calls", (r) => r.fulfill({ json: [] }));
  await page.locator("[data-inbox-error] button").click();
  await expect(page.locator("[data-empty]")).toBeVisible();
  await expect(page.locator("[data-inbox-error]")).toHaveCount(0);
});
test("Milano decisions navigate without issuing commands", async ({ page }) => {
  const writes = await fixture(page, true);
  await page.locator("[data-review=numbers]").click();
  await expect(page.locator("[data-panel=numbers]")).toHaveAttribute(
    "aria-pressed",
    "true",
  );
  await expect(page.locator("[data-decisions]")).toHaveCount(0);
  expect(writes).toEqual([]);
});

test("Switching letters closes private details and a new search clears selection", async ({
  page,
}) => {
  await fixture(page, false);
  await page.route("**/api/v1/calls/d", (r) =>
    r.fulfill({
      json: {
        id: "d",
        started: time,
        outcome: "partial",
        summary: "Delivery",
        transcript: ["Second call"],
      },
    }),
  );
  const rows = page.locator(".message");
  await rows.first().click();
  await page.locator(".letter summary").click();
  await expect(page.getByText("Martedì alle nove?")).toBeVisible();
  await rows.last().click();
  await expect(page.locator(".letter h2")).toHaveText("Delivery");
  await expect(page.getByText("Second call")).toBeHidden();
  await page.route("**/api/v1/calls", (r) =>
    r.request().headers()["x-search"] === "absent"
      ? r.fulfill({ json: [] })
      : r.fallback(),
  );
  await expect(page.locator(".inbox input")).toHaveCount(0);
  await page.locator("[data-search]").click();
  await expect(page.locator(".inbox input")).toBeFocused();
  await page.locator(".inbox input").fill("absent");
  await page.locator(".inbox input").press("Enter");
  await expect(page.locator("[data-empty]")).toBeVisible();
  await expect(page.locator(".letter")).toHaveCount(0);
  await page.locator(".inbox input").clear();
  await page.locator("[data-search]").click();
  await expect(rows).toHaveCount(2);
});

test("History follows explicit links only", async ({ page }) => {
  await fixture(page, false);
  await page.route("**/api/v1/tasks", (r) =>
    r.fulfill({
      json: [
        {
          id: "1",
          state: "completed",
          created: time,
          title: "Follow up",
          source_call: "c",
          result: "Friday at ten",
        },
        {
          id: "2",
          state: "completed",
          created: time,
          title: "Resulting call",
          call_id: "c",
        },
        {
          id: "3",
          state: "completed",
          created: time,
          title: "Unrelated",
          source_call: "d",
          result: "Not for this letter",
        },
      ],
    }),
  );
  await page.locator(".reload").click();
  await page.locator(".message").first().click();
  await expect(page.locator(".event")).toHaveCount(2);
  await expect(page.locator(".letter")).toContainText("Friday at ten");
  await expect(page.locator(".letter")).not.toContainText(
    "Not for this letter",
  );
});

test("Unfinished work stays actionable without inheriting booking authority", async ({
  page,
}) => {
  const writes = await fixture(page, false);
  await page.route("**/api/v1/tasks", (r) =>
    r.fulfill({
      json: ["partial", "unknown", "calling", "completed"].map((state, i) => ({
        id: "case" + i,
        title: "Visit " + i,
        created: time,
        state,
        booking: true,
        destination: "+14165550124",
        result: "Time",
        resolution: i === 3 ? "proposed" : "unverified",
      })),
    }),
  );
  await page.reload();
  await page.locator("[data-page='15']").click();
  await page.locator("[data-filter=attention]").click();
  await expect(page.locator("[data-task]")).toHaveCount(3);
  await page.locator("[data-task=unknown] [data-continue]").click();
  await expect(page.locator("form.compose input[aria-label]")).toHaveValue(
    "Visit 1",
  );
  await expect(page.locator("form.compose input[type=tel]")).toHaveValue("");
  await expect(page.locator("[data-booking]")).not.toBeChecked();
  await page.locator("[data-filter=calling]").click();
  await expect(page.locator("[data-task]")).toHaveCount(1);
  await expect(page.locator("[data-continue]")).toHaveCount(0);
  expect(writes).toEqual([]);
});

test("Older unresolved booking and explicit owner dispatch", async ({
  page,
}) => {
  const writes = await fixture(page, false);
  const row = {
    title: "Book at 19",
    destination: "+14165550124",
    booking: true,
    created: time,
    version: 4,
  };
  await page.route("**/api/v1/tasks", (r) =>
    r.fulfill({
      json:
        r.request().headers()["x-cursor"] === "t29"
          ? [{ ...row, id: "old", state: "unknown", resolution: "unverified" }]
          : Array.from({ length: 30 }, (_, i) => ({
              ...row,
              id: "t" + i,
              state: i ? "completed" : "draft",
              resolution: i ? "confirmed" : null,
            })),
    }),
  );
  await page.reload();
  await page.locator("[data-page='15']").click();
  await page.locator("[data-filter=attention]").click();
  await page.locator("[data-older]").click();
  await expect(
    page.locator("[data-task=unknown] [data-continue]"),
  ).toBeVisible();
  await expect(page.locator("[data-older]")).toHaveCount(0);
  await page.locator("[data-filter=draft]").click();
  await page.locator("[data-task=draft] button").first().click();
  await expect
    .poll(() => writes)
    .toEqual([
      [
        "POST",
        "tasks/t0/confirm",
        { version: 4, destination: row.destination, booking: true },
      ],
    ]);
});
