import { test, expect } from "@playwright/test";

const base = "http://127.0.0.1:4173";
test("Lean examples, modal and direct sign-in", async ({ page }) => {
  await page.route("**/api/v1/me", (r) => r.fulfill({ status: 401, json: {} }));
  await page.goto(base);
  await expect(page.locator("header a[href='/login']")).toBeVisible();
  await expect(page.locator(".scene h1")).toContainText("Мы звоним");
  await expect(page.locator("[data-story]")).toHaveCount(3);
  for (const [index, answer] of ["16:30", "48", "18:00"].entries()) {
    const story = page.locator("[data-story]").nth(index);
    await story.click();
    const popup = page.getByRole("dialog");
    await expect(popup).toContainText(answer);
    await popup.locator("summary").click();
    await expect(popup.locator("[lang=it]")).toBeVisible();
    await page.keyboard.press("Escape");
    await expect(story).toBeFocused();
  }
  await page.locator("header a[href='/login']").click();
  await expect(page).toHaveURL(base + "/");
  await expect(page.getByRole("dialog").locator("#sign-in")).toBeInViewport();
  await expect(page.locator("[data-email=open]")).toBeVisible();
  await page.locator("[data-email=open]").click();
  await page.locator("[data-email=address]").fill("person@example.invalid");
  await page.keyboard.press("Escape");
  await expect(page.locator("form")).toHaveCount(0);
  await expect(page.locator("header a[href='/login']")).toBeFocused();
  await page.goto(base + "/login");
  await expect(page).toHaveURL(base + "/login");
  await expect(page.locator("#sign-in")).toBeInViewport();
  await expect(page.locator(".scene")).toHaveCount(0);
  await expect(page.locator("[data-email=open]")).toBeVisible();
  await page.goBack();
  await expect(page.locator("form")).toHaveCount(0);
});

for (const lang of ["it", "ru", "en"])
  test(
    "Public notices without session or scripts " + lang,
    async ({ page, browser }) => {
      await page.route("**/api/v1/me", (r) =>
        r.fulfill({ status: 401, json: {} }),
      );
      await page.goto(base);
      await page.locator("header select").selectOption(lang);
      const reader = await browser.newPage({
        javaScriptEnabled: false,
        viewport: { width: 320, height: 700 },
      });
      const requests: string[] = [];
      reader.on("request", (r) => {
        if (r.url().includes("/api/") || !r.url().startsWith(base + "/"))
          requests.push(r.url());
      });
      for (const slug of [
        "support",
        "privacy",
        "terms",
        "refunds",
        "cookies",
      ]) {
        const href = "/" + lang + "/" + slug + ".html";
        await expect(
          page.locator('footer a[href="' + href + '"]'),
        ).toBeVisible();
        expect((await reader.goto(base + href))?.status()).toBe(200);
        await expect(reader.locator("script")).toHaveCount(0);
        await expect(reader.locator("title")).toHaveCount(1);
        await expect(reader).toHaveTitle(/.+ · hellofor\.me$/);
        await expect(reader.locator("html")).toHaveAttribute("lang", lang);
        await expect(reader.locator(".brand")).toHaveText("hellofor.me");
        if (slug === "terms" || slug === "privacy")
          await expect(reader.locator("main")).toContainText(
            "Aleksei Ratnikov",
          );
        await expect(reader.locator("main h1")).toBeVisible();
        await expect(reader.locator("main")).toHaveAttribute("lang", lang);
        await expect(
          reader.locator('a[href="mailto:support@hellofor.me"]').first(),
        ).toBeVisible();
        expect(
          await reader.evaluate(() => document.documentElement.scrollWidth),
        ).toBeLessThanOrEqual(320);
      }
      expect(requests).toEqual([]);
      await reader.close();
    },
  );

test("Storage notice is dismissible and stays dismissed", async ({ page }) => {
  await page.route("**/api/v1/me", (r) => r.fulfill({ status: 401, json: {} }));
  await page.goto(base);
  const notice = page.locator("[data-storage]");
  await expect(notice.locator("a")).toHaveAttribute("href", "/ru/cookies.html");
  await notice.locator("button").click();
  await page.reload();
  await expect(page.locator("[data-story]")).toHaveCount(3);
  await expect(notice).toHaveCount(0);
  await expect(page.locator("footer a[href='/ru/cookies.html']")).toBeVisible();
});
