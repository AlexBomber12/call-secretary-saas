import { test, expect } from "@playwright/test";
import { readFileSync } from "node:fs";

test("closed pilot makes no auth requests and accepts no invitations", async ({
  page,
}) => {
  const calls: string[] = [];
  page.on("request", (r) => {
    if (
      new URL(r.url()).origin !== "http://127.0.0.1:4173" ||
      r.url().includes("/api/")
    )
      calls.push(r.method());
  });
  const config = readFileSync("../deploy/server/nginx.conf", "utf8");
  const policy = config.match(
    /add_header Content-Security-Policy "([^"]+)"/,
  )?.[1];
  if (!policy) throw Error("Missing preparation CSP");
  await page.route("http://127.0.0.1:4173/", async (route) => {
    const response = await route.fetch();
    await route.fulfill({
      response,
      headers: { ...response.headers(), "content-security-policy": policy },
    });
  });
  await page.goto("http://127.0.0.1:4173/");
  for (const [locale, text] of [
    ["ru", "Приём звонков отключён"],
    ["it", "Chiamate disattivate"],
    ["en", "Calls disabled"],
  ]) {
    await page.locator("header select").selectOption(locale);
    await expect(page.getByRole("heading", { name: text })).toBeVisible({
      timeout: 2000,
    });
    await expect(page.locator("form,input")).toHaveCount(0);
  }
  expect(calls).toEqual([]);
});
