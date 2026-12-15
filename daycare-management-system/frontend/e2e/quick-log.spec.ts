import { test, expect } from '@playwright/test';
import { authFile, FAMILY_A } from './accounts';

test.use({ storageState: authFile('staff') });

test('quick log: pick a child, tap a button, see it logged', async ({ page }) => {
  await page.goto('/activities');
  const bar = page.getByRole('region', { name: 'Quick log' });
  await expect(bar.getByRole('heading', { name: 'Quick Log' })).toBeVisible();

  await bar.getByRole('button', { name: new RegExp(FAMILY_A.child.first) }).click();
  await expect(bar.getByRole('button', { name: new RegExp(FAMILY_A.child.first) })).toHaveAttribute('aria-pressed', 'true');

  // Tap the first quick-log button (defaults are seeded on first use).
  const tap = bar.locator('p:has-text("2. Tap to log") + div button').first();
  const label = (await tap.innerText()).trim();
  await tap.click();
  await expect(bar.getByRole('status')).toHaveText(`Logged ${label} for ${FAMILY_A.child.first}`);
});
