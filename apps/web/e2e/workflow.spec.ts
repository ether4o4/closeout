import { test, expect } from "@playwright/test";
import { ensureAuthed, ensureDemo } from "./helpers";

test.describe("core workflow (demo workspace)", () => {
  test.beforeEach(async ({ page }) => {
    await ensureAuthed(page);
    await ensureDemo(page);
  });

  test("Today shows a single recommended project to ship next", async ({ page }) => {
    await page.goto("/");
    await expect(page.getByText("Ship Next").first()).toBeVisible({ timeout: 15000 });
    // The recommended project + a next action are present.
    await expect(page.getByText("Largest blocker").first()).toBeVisible();
    await expect(page.getByText("Smallest credible release").first()).toBeVisible();
  });

  test("Portfolio lists the analyzed repositories", async ({ page }) => {
    await page.goto("/portfolio");
    await expect(page.getByText("pulse-dashboard").first()).toBeVisible({ timeout: 15000 });
    await expect(page.getByText("aurora-notes").first()).toBeVisible();
  });

  test("Families surfaces detected product families", async ({ page }) => {
    await page.goto("/families");
    // Family canonical name (not a nav label) confirms detection rendered.
    await expect(page.getByText("Aurora Notes").first()).toBeVisible({ timeout: 15000 });
  });

  test("Dossier opens with evidence-backed detail", async ({ page }) => {
    await page.goto("/");
    // The Today screen's primary action links to the recommended project's dossier.
    await page.getByRole("link", { name: /Open project dossier/i }).click();
    await expect(page).toHaveURL(/\/portfolio\/\d+/);
    // The dossier header shows the recommended repository name (not a nav label).
    await expect(page.getByText("pulse-dashboard").first()).toBeVisible({ timeout: 15000 });
  });
});
