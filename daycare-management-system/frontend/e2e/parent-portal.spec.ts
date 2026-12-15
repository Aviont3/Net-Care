import { test, expect } from '@playwright/test';
import { authFile, FAMILY_A } from './accounts';

test.use({ storageState: authFile('parentA') });

test('parent portal shows their child and their check-in QR code', async ({ page }) => {
  await page.goto('/parent');
  await expect(page.getByText(FAMILY_A.child.first).first()).toBeVisible();
  await expect(page.getByText('Check-in QR code')).toBeVisible();
});
