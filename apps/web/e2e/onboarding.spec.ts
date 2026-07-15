import { test, expect } from "@playwright/test";
import { ensureAuthed } from "./helpers";

test("first-run communicates purpose and creates the owner account", async ({ page }) => {
  await page.goto("/");
  // The onboarding must state the product purpose.
  await expect(page.getByText("Know what exists")).toBeVisible();
  await expect(page.getByText("What have I already built?")).toBeVisible();
  await ensureAuthed(page);
  // We are in the app shell (works on both desktop sidebar and mobile layout).
  await expect(page.getByTestId("app-shell")).toBeVisible();
});
