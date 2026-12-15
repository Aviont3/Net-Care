import { test, expect } from '@playwright/test';
import { authFile, FAMILY_A } from './accounts';

/**
 * Family billing (#40): an admin sets tuition, bills the month, records a
 * cash payment, and the parent sees the bill and remaining balance.
 * Runs in order: the parent check depends on the admin steps.
 */
test.describe.configure({ mode: 'serial' });

const firstOfMonth = () => {
  const d = new Date();
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-01`;
};

test.describe('Admin bills a family', () => {
  test.use({ storageState: authFile('admin') });

  test('tuition plan, monthly invoice and a cash payment', async ({ page }) => {
    await page.goto('/billing?tab=plans');
    await expect(page.getByRole('heading', { name: 'Billing', exact: true })).toBeVisible();

    await page.getByLabel('Child').selectOption({ label: `${FAMILY_A.child.first} ${FAMILY_A.child.last}` });
    await page.getByLabel('Amount per charge').fill('500');
    await page.getByLabel('How often').selectOption('monthly');
    await page.getByLabel('First charge date').fill(firstOfMonth());
    await page.getByRole('button', { name: 'Save plan' }).click();
    await expect(page.getByRole('cell', { name: `${FAMILY_A.child.first} ${FAMILY_A.child.last}` })).toBeVisible();

    await page.getByRole('tab', { name: 'Invoices' }).click();
    await page.getByRole('button', { name: 'Preview' }).click();
    await expect(page.getByText(/Preview: \d+ famil/)).toBeVisible();
    await page.getByRole('button', { name: 'Create and email invoices' }).click();
    await expect(page.getByText(/Created 1 invoice for \$500\.00/)).toBeVisible();

    await page.getByRole('cell', { name: FAMILY_A.parent }).click();
    const drawer = page.getByRole('dialog');
    await expect(drawer.getByText('Balance due')).toBeVisible();
    await drawer.getByLabel('Amount').first().fill('200');
    await drawer.getByLabel('Method').selectOption('cash');
    await drawer.getByRole('button', { name: 'Record payment' }).click();
    await expect(drawer.getByText('Payment recorded and receipt emailed.')).toBeVisible();
    await expect(drawer.locator('tfoot')).toContainText('$300.00');
  });

  test('billing settings save', async ({ page }) => {
    await page.goto('/billing?tab=settings');
    await page.getByLabel('Add a late fee to overdue invoices').check();
    await page.getByRole('button', { name: 'Save billing settings' }).click();
    await expect(page.getByText('Billing settings saved.')).toBeVisible();
    await expect(page.getByText(/off until Stripe keys are added/)).toBeVisible();
  });
});

test.describe('Parent sees their bill', () => {
  test.use({ storageState: authFile('parentA') });

  test('balance and payment history in the parent portal', async ({ page }) => {
    await page.goto('/parent');
    const billing = page.getByRole('region', { name: 'Billing' });
    await expect(billing).toBeVisible();
    await expect(billing.getByText('$300.00').first()).toBeVisible();
    await expect(billing.getByText('Please pay the center by cash or check.')).toBeVisible();
    await expect(billing.getByText('Payment history')).toBeVisible();
  });
});

test.describe('Staff cannot open billing', () => {
  test.use({ storageState: authFile('staff') });

  test('staff are sent to the dashboard', async ({ page }) => {
    await page.goto('/billing');
    await expect(page).toHaveURL(/\/dashboard$/);
  });
});
