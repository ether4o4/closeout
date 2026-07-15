// Screenshot capture (excluded from the normal suite via testIgnore).
// Run explicitly:  npx playwright test capture.spec.ts
import { test } from "@playwright/test";
import { mkdirSync } from "fs";
import { ensureAuthed, ensureDemo } from "./helpers";

const OUT = "../../docs/screenshots/";

const PAGES: [string, string][] = [
  ["/", "today"],
  ["/portfolio", "portfolio"],
  ["/families", "families"],
  ["/build", "buildroom"],
  ["/ledger", "ledger"],
  ["/releases", "releases"],
  ["/settings", "settings"],
];

test("capture screenshots", async ({ page }, info) => {
  test.skip(!process.env.CAPTURE, "Set CAPTURE=1 to generate screenshots");
  mkdirSync(OUT, { recursive: true });
  await ensureAuthed(page);
  await ensureDemo(page);
  const prefix = info.project.name === "mobile" ? "phone" : "desktop";

  for (const [path, name] of PAGES) {
    await page.goto(path);
    await page.waitForTimeout(1600);
    await page.screenshot({ path: `${OUT}${prefix}-${name}.png` });
  }
  // Dossier (via the Today primary action).
  await page.goto("/");
  await page.getByRole("link", { name: /Open project dossier/i }).click();
  await page.waitForTimeout(1800);
  await page.screenshot({ path: `${OUT}${prefix}-dossier.png` });
});
