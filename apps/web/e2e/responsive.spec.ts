import { test, expect } from "@playwright/test";
import { ensureAuthed, ensureDemo } from "./helpers";

test("layout adapts between phone and desktop", async ({ page }, testInfo) => {
  await ensureAuthed(page);
  await ensureDemo(page);
  await page.goto("/");
  await expect(page.getByText("Ship Next").first()).toBeVisible({ timeout: 15000 });

  if (testInfo.project.name === "mobile") {
    // Phone: bottom navigation is used; the desktop sidebar is hidden.
    await expect(page.locator(".bottom-nav")).toBeVisible();
    await expect(page.locator(".sidebar")).toBeHidden();
  } else {
    // Desktop: sidebar navigation is used; the bottom nav is hidden.
    await expect(page.locator(".sidebar")).toBeVisible();
    await expect(page.locator(".bottom-nav")).toBeHidden();
  }
});
