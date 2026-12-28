import { test, expect, type Page } from '@playwright/test';
import { authFile } from './accounts';
import { API_URL } from './env';
import { apiToken } from './helpers';

const PHONE = { width: 390, height: 844 };

async function overflowPx(page: Page) {
  return page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
}

test.describe('Pricing trial CTAs', () => {
  test('plan buttons open a trial request instead of invite-only registration', async ({ page }) => {
    await page.goto('/pricing');
    await page.getByRole('link', { name: 'Start 30-day free trial' }).first().click();
    await expect(page).toHaveURL(/\/start-trial\?plan=home$/);
    await expect(page.getByRole('heading', { name: 'Start your 30-day free trial' })).toBeVisible();
    await expect(page.getByText(/ask your center for an invite link/i)).toHaveCount(0);

    await page.getByLabel('Your name').fill('Pat Provider');
    await page.getByLabel('Work email').fill('pat.provider@e2e.example.com');
    await page.getByLabel('Program name').fill("Pat's Day Care");
    await page.getByRole('button', { name: 'Request trial' }).click();
    await expect(page.getByRole('heading', { name: 'Thank you!' })).toBeVisible();
  });

  test('old register?plan links land on the trial request', async ({ page }) => {
    await page.goto('/register?plan=center');
    await expect(page).toHaveURL(/\/start-trial\?plan=center$/);
    await expect(page.getByLabel('Plan')).toHaveValue('center');
  });
});

test.describe('Enrollment wizard validation', () => {
  test.use({ storageState: authFile('staff') });

  test('rejects a bad email, allows a blank email, and requires two emergency contacts', async ({ page }) => {
    await page.goto('/enroll');
    await page.getByLabel('First Name').fill('Sam');
    await page.getByLabel('Last Name').fill('Guardian');
    await page.getByLabel('Primary Phone').fill('312-555-0100');
    await page.getByLabel('Email', { exact: true }).fill('not-an-email');
    await page.getByRole('button', { name: 'Next →' }).click();
    await expect(page.getByRole('alert')).toContainText('valid email');
    await expect(page.getByRole('heading', { name: 'Guardian 1' })).toBeVisible();

    await page.getByLabel('Email', { exact: true }).fill('');
    await page.getByRole('button', { name: 'Next →' }).click();
    await expect(page.getByRole('heading', { name: 'Child 1' })).toBeVisible();

    await page.getByLabel('First Name').fill('Kid');
    await page.getByLabel('Last Name').fill('Enroll');
    await page.locator('input[type="date"]').nth(0).fill('2023-01-15');
    await page.locator('input[type="date"]').nth(1).fill('2026-01-05');
    await page.getByRole('button', { name: 'Next →' }).click();
    await expect(page.getByText('DCFS requires at least 2 emergency contacts.')).toBeVisible();

    await page.getByPlaceholder('Jane Smith').nth(0).fill('Only One');
    await page.getByPlaceholder('Grandmother, Aunt...').nth(0).fill('Aunt');
    await page.getByPlaceholder('312-555-0000').nth(0).fill('312-555-0111');
    await page.getByRole('button', { name: 'Next →' }).click();
    await expect(page.getByRole('alert')).toContainText('emergency contact');
    await expect(page.getByRole('heading', { name: /Review/ })).toHaveCount(0);

    await page.getByPlaceholder('Jane Smith').nth(1).fill('Second Contact');
    await page.getByPlaceholder('Grandmother, Aunt...').nth(1).fill('Uncle');
    await page.getByPlaceholder('312-555-0000').nth(1).fill('312-555-0222');
    await page.getByRole('button', { name: 'Next →' }).click();
    await expect(page.getByRole('heading', { name: /Guardians/ })).toBeVisible();
    await expect(page.getByRole('button', { name: /Enroll Family/ })).toBeVisible();
  });
});

test.describe('Enrollment settings totals', () => {
  test.use({ storageState: authFile('admin') });

  test('Total enrolled excludes held offer spots', async ({ page, request }) => {
    const headers = { Authorization: `Bearer ${await apiToken(request, 'admin')}` };
    const api = (path: string) => `${API_URL}/api/v1${path}`;
    const groupName = `QA Held ${Date.now()}`;
    const made = await request.post(api('/age-groups/'), {
      headers, data: { name: groupName, min_age_months: 0, max_age_months: 12, licensed_capacity: 20 },
    });
    expect(made.ok(), await made.text()).toBeTruthy();
    const group = await made.json();

    const last = `Held${Date.now()}`;
    const born = new Date(); born.setDate(born.getDate() - 60);
    const created = await request.post(api('/leads/'), {
      headers,
      data: {
        parent_first_name: 'Holly', parent_last_name: last, email: `holly.${last}@e2e.example.com`,
        phone: '312-555-0166', source: 'phone',
        children: [{ first_name: 'HeldKid', birth_date: born.toISOString().slice(0, 10), days_needed: [] }],
      },
    });
    expect(created.ok(), await created.text()).toBeTruthy();
    const lead = await created.json();
    expect((await request.post(api(`/leads/${lead.id}/stage`), { headers, data: { stage: 'waitlisted' } })).ok()).toBeTruthy();

    await page.goto('/waitlist');
    const row = page.getByRole('listitem').filter({ hasText: `Holly ${last}` });
    await row.getByRole('button', { name: 'Offer spot' }).click();
    const dialog = page.getByRole('dialog', { name: 'Offer a spot' });
    const skip = dialog.getByLabel(/Why offer to this family first/);
    if (await skip.count()) await skip.fill('QA held-spot check');
    await dialog.getByRole('button', { name: 'Send offer' }).click();
    await expect(page.getByText(`Offer sent to Holly ${last}.`)).toBeVisible();

    const capacity = await (await request.get(api('/age-groups/capacity'), { headers })).json();
    const heldGroup = capacity.find((g: { id: string }) => g.id === group.id);
    expect(heldGroup.held_spots).toBeGreaterThanOrEqual(1);

    await page.goto('/enrollment-settings');
    const table = page.getByRole('table');
    const groupRow = table.getByRole('row').filter({ hasText: groupName });
    await expect(groupRow).toContainText(String(heldGroup.enrolled_count));
    const totalRow = table.getByRole('row').filter({ hasText: 'Total' });
    const enrolledTotal = capacity.reduce((s: number, g: { enrolled_count: number }) => s + g.enrolled_count, 0);
    const heldTotal = capacity.reduce((s: number, g: { held_spots: number }) => s + g.held_spots, 0);
    await expect(totalRow.locator('td').nth(2)).toHaveText(String(enrolledTotal));
    await expect(totalRow.locator('td').nth(3)).toHaveText(String(heldTotal));
  });
});

test.describe('Phone layouts at 390×844', () => {
  test.use({ viewport: PHONE });

  test('pricing and trial request fit the screen', async ({ page }) => {
    await page.goto('/pricing');
    await page.waitForLoadState('networkidle');
    expect(await overflowPx(page)).toBe(0);
    await page.goto('/start-trial?plan=home');
    await page.waitForLoadState('networkidle');
    expect(await overflowPx(page)).toBe(0);
  });
});

test.describe('Admin phone layouts at 390×844', () => {
  test.use({ storageState: authFile('admin'), viewport: PHONE });

  test('enrollment settings inquiry form, billing tuition plans, and enroll wizard fit the screen', async ({ page }) => {
    await page.goto('/enrollment-settings');
    await page.getByRole('button', { name: 'Inquiry form' }).click();
    await expect(page.getByRole('heading', { name: 'Share a link' })).toBeVisible();
    await expect(page.getByRole('link', { name: 'Open' })).toBeVisible();
    expect(await overflowPx(page)).toBe(0);

    await page.goto('/billing?tab=plans');
    await expect(page.getByRole('heading', { name: 'Add a tuition plan' })).toBeVisible();
    expect(await overflowPx(page)).toBe(0);

    await page.goto('/enroll');
    await expect(page.getByText('Review & Submit')).toBeVisible();
    expect(await overflowPx(page)).toBe(0);
  });
});
