import { test, expect } from '@playwright/test';
import { authFile } from './accounts';
import { API_URL } from './env';
import { apiToken } from './helpers';

test.use({ storageState: authFile('admin') });

const isoDay = (d: Date) => d.toISOString().slice(0, 10);

test('admin offers a waitlist spot and the parent accepts it from their link', async ({ page, request, browser }) => {
  const headers = { Authorization: `Bearer ${await apiToken(request, 'admin')}` };
  const api = (path: string) => `${API_URL}/api/v1${path}`;

  const groups = await (await request.get(api('/age-groups/'), { headers })).json();
  if (!groups.some((g: { min_age_months: number }) => g.min_age_months === 0)) {
    const made = await request.post(api('/age-groups/'), {
      headers, data: { name: 'E2E Infant', min_age_months: 0, max_age_months: 15, licensed_capacity: 6 },
    });
    expect(made.ok(), await made.text()).toBeTruthy();
  }

  const last = `Waitlist${Date.now()}`;
  const born = new Date(); born.setDate(born.getDate() - 150);
  const created = await request.post(api('/leads/'), {
    headers,
    data: {
      parent_first_name: 'Wendy', parent_last_name: last, email: 'wendy.waitlist@e2e.example.com', source: 'phone',
      children: [{ first_name: 'Willa', birth_date: isoDay(born), days_needed: [] }],
    },
  });
  expect(created.ok(), await created.text()).toBeTruthy();
  const lead = await created.json();
  expect((await request.post(api(`/leads/${lead.id}/stage`), { headers, data: { stage: 'waitlisted' } })).ok()).toBeTruthy();

  await page.goto('/waitlist');
  const row = page.getByRole('listitem').filter({ hasText: `Wendy ${last}` });
  await row.getByRole('button', { name: 'Offer spot' }).click();
  const dialog = page.getByRole('dialog', { name: 'Offer a spot' });
  const skip = dialog.getByLabel(/Why offer to this family first/);
  if (await skip.count()) await skip.fill('E2E run');
  await dialog.getByRole('button', { name: 'Send offer' }).click();
  await expect(page.getByText(`Offer sent to Wendy ${last}.`)).toBeVisible();
  await expect(page.getByRole('row').filter({ hasText: last })).toContainText('Waiting');

  const detail = await (await request.get(api(`/leads/${lead.id}`), { headers })).json();
  const statusPath = new URL(detail.status_link).pathname;

  // The parent needs no account: open the link in a fresh, signed-out browser.
  const parent = await browser.newContext();
  const parentPage = await parent.newPage();
  await parentPage.goto(statusPath);
  await expect(parentPage.getByRole('heading', { name: 'A spot is open for Willa!' })).toBeVisible();
  await parentPage.getByRole('button', { name: 'Accept the spot' }).click();
  await expect(parentPage.getByText(/Wonderful!/)).toBeVisible();
  await expect(parentPage.getByRole('heading', { name: 'You accepted a spot for Willa' })).toBeVisible();
  await parent.close();

  await page.reload();
  await expect(page.getByRole('row').filter({ hasText: last })).toContainText('Accepted');
});
