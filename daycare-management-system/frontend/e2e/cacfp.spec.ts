import { test, expect } from '@playwright/test';
import { authFile } from './accounts';

test.use({ storageState: authFile('admin') });

test('CACFP claims page shows the month claim and claim-ready checklist', async ({ page }) => {
  await page.goto('/cacfp');
  await expect(page.getByRole('heading', { name: 'CACFP Claims', level: 1 })).toBeVisible();
  await expect(page.getByLabel('Claim month')).toBeVisible();
  await expect(page.getByLabel('Claim year')).toBeVisible();
  await expect(page.getByRole('heading', { name: 'Claim-ready checklist' })).toBeVisible();
  await expect(page.getByText('Estimated reimbursement')).toBeVisible();
});
