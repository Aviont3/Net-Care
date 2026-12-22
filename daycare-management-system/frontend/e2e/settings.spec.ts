import { test, expect } from '@playwright/test';
import { authFile } from './accounts';

test.use({ storageState: authFile('admin') });

test('export all data downloads a ZIP', async ({ page }) => {
  await page.goto('/settings');
  const download = page.waitForEvent('download');
  await page.getByRole('button', { name: 'Export all data' }).click();
  const file = await download;
  expect(file.suggestedFilename()).toMatch(/^netcare-export-\d{4}-\d{2}-\d{2}\.zip$/);
  await expect(page.getByText('Export downloaded.')).toBeVisible();
});

test('CSV import previews, then creates the family', async ({ page }) => {
  const csv = [
    'First Name,Last Name,Date of Birth,Parent 1 First Name,Parent 1 Last Name,Parent 1 Email,Parent 1 Phone',
    'Cora,Csvimport,2022-03-04,Carl,Csvimport,carl.csv@e2e.example.com,312-555-0199',
  ].join('\n');

  await page.goto('/settings');
  const card = page.locator('section, div').filter({ has: page.getByRole('heading', { name: 'Import families' }) }).last();
  await card.locator('input[type="file"]').setInputFiles({
    name: 'families.csv',
    mimeType: 'text/csv',
    buffer: Buffer.from(csv),
  });

  await expect(card.getByRole('cell', { name: /Cora/ })).toBeVisible();
  await card.getByRole('button', { name: /^Import 1 child$/ }).click();
  await expect(card.getByText(/Imported 1 child/)).toBeVisible();

  // The imported child now shows up in the children list.
  await page.goto('/children');
  await expect(page.getByRole('button', { name: 'Cora Csvimport' })).toBeVisible();
});
