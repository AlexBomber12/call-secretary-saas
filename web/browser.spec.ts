import { test, expect } from "@playwright/test";
for (const width of [360, 1280])
  for (const locale of ["ru", "it", "en"]) {
    test(locale + width, async ({ page }) => {
      await page.setViewportSize({ width, height: 820 });
      await page.route("**/api/v1/me", (r) =>
        r.fulfill({ status: 401, json: {} }),
      );
      await page.goto("http://127.0.0.1:4173/");
      await page.locator("header select").selectOption(locale);
      await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
      if (width === 360)
        await expect(page.locator('header a[href="/login"]')).toBeVisible();
      await expect(page.locator(".hero")).toContainText("ChatGPT");
      await expect(page.locator("[data-scenario]")).toHaveCount(2);
      await expect(page.locator("[data-sandbox]")).toContainText(
        /учебн|simulat|simula/i,
      );
      await expect(page.locator("input")).toHaveCount(0);
      expect(
        await page.evaluate(() => document.documentElement.scrollWidth),
      ).toBeLessThanOrEqual(width);
      await page.screenshot({
        path: "test-results/home-" + locale + width + ".png",
      });
      await page.locator('header a[href="/login"]').click();
      await expect(page.locator("input")).toHaveAccessibleName(/.+/);
      expect(
        await page.evaluate(() => document.documentElement.scrollWidth),
      ).toBeLessThanOrEqual(width);
      await page.screenshot({
        path: "test-results/" + locale + width + ".png",
      });
    });
  }

for (const reduced of [false, true])
  test("local café motion " + reduced, async ({ page }) => {
    const media: string[] = [];
    await page.route("**/api/v1/me", (r) =>
      r.fulfill({ status: 401, json: {} }),
    );
    page.on("request", (r) => {
      if (r.resourceType() === "media") media.push(r.url());
    });
    await page.emulateMedia({
      reducedMotion: reduced ? "reduce" : "no-preference",
    });
    await page.goto("http://127.0.0.1:4173/");
    const toggle = page.locator('.hero button[aria-controls="cafe"]');
    await expect(toggle).toBeVisible();
    const playing = () =>
      page
        .locator("#cafe")
        .evaluate(
          (v: HTMLVideoElement) =>
            v.muted &&
            v.loop &&
            v.playsInline &&
            !v.paused &&
            v.currentTime > 0,
        );
    if (reduced) {
      expect(media).toEqual([]);
      await toggle.click();
    }
    await expect.poll(playing).toBe(true);
    expect(media.length).toBeGreaterThan(0);
    expect(
      media.every((url) => new URL(url).origin === "http://127.0.0.1:4173"),
    ).toBe(true);
    await toggle.click();
    await expect.poll(playing).toBe(false);
    await expect(page.locator("input")).toHaveCount(0);
    await page.locator('header a[href="/login"]').click();
    await expect(page.locator("input")).toBeEditable();
  });

test("missing café clip keeps invitation and still available", async ({
  page,
}) => {
  await page.route("**/api/v1/me", (r) => r.fulfill({ status: 401, json: {} }));
  await page.route("**/*.webm", (r) => r.abort());
  await page.goto("http://127.0.0.1:4173/");
  await expect(page.locator("#cafe")).toBeHidden();
  await expect(page.locator(".scene img")).toBeVisible();
  await expect(page.locator("input")).toHaveCount(0);
  await page.locator('header a[href="/login"]').click();
  await expect(page.locator("input")).toBeEditable();
});
