import { test, expect } from '@playwright/test';

test('setup screen screenshot', async ({ page }) => {
  await page.goto('/');
  await expect(page.locator('h1')).toContainText('Starship');
  await page.screenshot({ path: 'docs/screenshots/setup-screen.png', fullPage: true });
});