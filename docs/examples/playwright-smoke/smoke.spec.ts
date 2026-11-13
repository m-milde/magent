import { test, expect } from "@playwright/test";

// Copy to YOUR_PROJECT/tests/smoke.spec.ts and adapt selectors.
test("theme toggle changes body class and background", async ({ page }) => {
  await page.goto("/index.html");
  const body = page.locator("body");
  const before = await body.evaluate((el) => getComputedStyle(el).backgroundColor);
  await page.locator("#theme-toggle").click();
  await expect(body).toHaveClass(/dark-mode/);
  const after = await body.evaluate((el) => getComputedStyle(el).backgroundColor);
  expect(after).not.toBe(before);
});
