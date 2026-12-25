import { test, expect, type Page } from "@playwright/test";

const time = "2026-03-20T09:00:00Z";
const base = "http://127.0.0.1:4173";
test("Milano entry and four silent scenes",async({page})=>{
  await page.route("**/api/v1/me", r=>r.fulfill({status:401,json:{}}))
  await page.goto(base);
  await expect(page.locator("header a[href='#sign-in']")).toBeVisible()
  await expect(page.locator("[data-frame]")).toHaveCount(4)
  await expect(page.locator("[data-frame]").last()).toContainText("41")
  await expect(page.locator(".scene h1")).toContainText("говорит Лея")
  await page.locator("header a[href='#sign-in']").click()
  await expect(page.locator("#sign-in")).toBeInViewport()
})
