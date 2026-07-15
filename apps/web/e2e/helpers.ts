import { Page, expect } from "@playwright/test";

export const CREDS = { username: "e2e_owner", password: "e2e_password_123" };

/** Register the owner if none exists, otherwise sign in. Lands in the app shell. */
export async function ensureAuthed(page: Page) {
  await page.goto("/");
  await page.getByTestId("onb-username").waitFor({ state: "visible" });
  await page.getByTestId("onb-username").fill(CREDS.username);
  await page.getByTestId("onb-password").fill(CREDS.password);
  const confirm = page.getByTestId("onb-confirm");
  if (await confirm.isVisible().catch(() => false)) {
    await confirm.fill(CREDS.password);
  }
  await page.getByTestId("onb-submit").click();
  // The app shell renders only after authentication (present on desktop + mobile).
  await expect(page.getByTestId("app-shell")).toBeVisible({ timeout: 20000 });
}

/**
 * Ensure the demo workspace exists and every subsequent navigation uses the
 * Demo scope deterministically (via localStorage, before React mounts).
 */
export async function ensureDemo(page: Page) {
  await page.addInitScript(() => localStorage.setItem("closeout_scope", "demo"));
  const csrf = (await page.context().cookies()).find((c) => c.name === "closeout_csrf")?.value || "";
  const status = await page.request.get("/api/demo/status").then((r) => r.json()).catch(() => ({ enabled: false }));
  if (!status.enabled) {
    await page.request.post("/api/demo/enable", { headers: { "X-CSRF-Token": csrf } });
  }
}
