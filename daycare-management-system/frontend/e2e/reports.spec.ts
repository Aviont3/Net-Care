import { test, expect } from '@playwright/test';
import { authFile } from './accounts';

test.describe('Reports page (staff)', () => {
  test.use({ storageState: authFile('staff') });

  test('shows the attendance report and exports a table as CSV', async ({ page }) => {
    await page.goto('/reports');
    await expect(page.getByRole('heading', { name: 'Reports', exact: true })).toBeVisible();
    await expect(page.getByRole('tab', { name: 'Attendance' })).toHaveAttribute('aria-selected', 'true');
    await expect(page.getByText('Days open')).toBeVisible();
    // Billing is admin-only.
    await expect(page.getByRole('tab', { name: 'Billing' })).toHaveCount(0);

    const download = page.waitForEvent('download');
    await page.getByRole('button', { name: 'Download CSV' }).first().click();
    expect((await download).suggestedFilename()).toMatch(/^attendance_by_child_\d{4}-\d{2}-\d{2}_\d{4}-\d{2}-\d{2}\.csv$/);

    await page.getByRole('tab', { name: 'Health & safety' }).click();
    await expect(page.getByRole('heading', { name: 'Incident log' })).toBeVisible();
  });
});

test.describe('Reports page (admin)', () => {
  test.use({ storageState: authFile('admin') });

  test('admin can open the billing report', async ({ page }) => {
    await page.goto('/reports');
    await page.getByRole('tab', { name: 'Billing' }).click();
    await expect(page.getByRole('heading', { name: 'Family balances' })).toBeVisible();
    await expect(page.getByText('Outstanding now')).toBeVisible();
    await expect(page.getByRole('link', { name: /Licensing visit report/ })).toBeVisible();
  });
});
