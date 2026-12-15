import { expect, test, type Page } from "@playwright/test";

const shots = "docs/screenshots";

async function flyUntilOutcome(page: Page, query: string, midShot: string, endShot: string) {
  await page.goto("/" + query);
  await expect(page.locator("#hud")).toBeVisible();
  // Mid-descent shot once the landing burn is lit.
  await page.waitForFunction(() => {
    const alt = Number(document.querySelector("#hud-alt")?.textContent ?? "99999");
    const thr = document.querySelector("#hud-thr")?.textContent ?? "0%";
    return alt < 450 && thr !== "0%";
  }, undefined, { timeout: 150_000 });
  await page.screenshot({ path: `${shots}/${midShot}` });
  await expect(page.locator("#result")).toBeVisible({ timeout: 150_000 });
  await page.screenshot({ path: `${shots}/${endShot}` });
  return (await page.locator("#result").innerText()).replace(/\s+/g, " ");
}

test("setup screen lists every site and opens Credits", async ({ page }) => {
  await page.goto("/");
  await expect(page.locator("h1")).toContainText("Starship");
  await expect(page.locator("#site option")).toHaveCount(4);
  await expect(page.locator("#site")).toContainText("Illinois (fictional)");
  await page.waitForTimeout(1500);
  await page.screenshot({ path: `${shots}/setup-screen.png` });
  await page.click("#open-credits");
  await expect(page.locator("#credits")).toContainText("OpenStreetMap");
  await page.screenshot({ path: `${shots}/credits.png` });
});

test("autopilot catches Super Heavy at Starbase Pad A", async ({ page }) => {
  const text = await flyUntilOutcome(page, "?vehicle=booster&site=starbase&pad=A&dest=earth&autopilot=1", "starbase-booster-catch.png", "starbase-booster-caught.png");
  expect(text).toContain("Caught");
});

test("autopilot catches the ship at Starbase Pad B (OLP-2)", async ({ page }) => {
  const text = await flyUntilOutcome(page, "?vehicle=ship&site=starbase&pad=B&dest=earth&autopilot=1", "starbase-ship-catch.png", "starbase-ship-caught.png");
  expect(text).toContain("Caught");
});

test("autopilot lands the ship on Mars", async ({ page }) => {
  const text = await flyUntilOutcome(page, "?vehicle=ship&site=starbase&pad=A&dest=mars&autopilot=1", "mars-ship-landing.png", "mars-ship-landed.png");
  expect(text).toContain("Landed");
});

test("autopilot lands the ship on the Moon", async ({ page }) => {
  const text = await flyUntilOutcome(page, "?vehicle=ship&site=lc39a&pad=A&dest=moon&autopilot=1", "moon-ship-landing.png", "moon-ship-landed.png");
  expect(text).toContain("Landed");
});

test("manual throttle responds", async ({ page }) => {
  await page.goto("/?vehicle=booster&site=starbase&pad=B&dest=earth&autopilot=0");
  await expect(page.locator("#hud")).toBeVisible();
  await page.keyboard.down("f");
  await page.waitForTimeout(2500);
  const thr = await page.locator("#hud-thr").innerText();
  await page.keyboard.up("f");
  expect(Number(thr.replace("%", ""))).toBeGreaterThan(0);
});
