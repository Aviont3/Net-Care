import { test, expect } from '@playwright/test';
import { authFile } from './accounts';
import { API_URL } from './env';
import { apiToken } from './helpers';

test.use({ storageState: authFile('admin') });

const isoDay = (d: Date) => d.toISOString().slice(0, 10);

test('admin offers a spot, the parent accepts from their link, admin enrolls the child', async ({ page, request, browser }) => {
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
      parent_first_name: 'Wendy', parent_last_name: last, email: 'wendy.waitlist@e2e.example.com', phone: '312-555-0142', source: 'phone',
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
  const accepted = page.getByRole('row').filter({ hasText: last });
  await expect(accepted).toContainText('Accepted');

  // Enroll from the accepted offer: the wizard is prefilled from the inquiry.
  await accepted.getByRole('link', { name: 'Enroll' }).click();
  await expect(page.getByText(/Enrolling Willa from the waitlist/)).toBeVisible();
  await expect(page.getByPlaceholder('312-555-0123')).toHaveValue('312-555-0142');
  await page.getByRole('button', { name: 'Next →' }).click(); // guardians
  await page.getByRole('button', { name: 'Next →' }).click(); // children
  await page.getByPlaceholder('Jane Smith').fill('Grace Grandma');
  await page.getByPlaceholder('Grandmother, Aunt...').fill('Grandmother');
  await page.getByPlaceholder('312-555-0000').fill('312-555-0177');
  await page.getByRole('button', { name: '+ Add emergency contact' }).click();
  await page.getByPlaceholder('Jane Smith').nth(1).fill('Sam Neighbor');
  await page.getByPlaceholder('Grandmother, Aunt...').nth(1).fill('Neighbor');
  await page.getByPlaceholder('312-555-0000').nth(1).fill('312-555-0188');
  await page.getByRole('button', { name: 'Next →' }).click(); // emergency contacts
  await page.getByRole('button', { name: /Enroll Family/ }).click();
  await expect(page.getByRole('heading', { name: /Willa .* enrolled/ })).toBeVisible();
  await page.getByRole('link', { name: 'Done' }).click();
  await expect(page).toHaveURL(/\/waitlist$/);
  await expect(page.getByRole('row').filter({ hasText: last })).toHaveCount(0);

  const after = await (await request.get(api(`/leads/${lead.id}`), { headers })).json();
  expect(after.stage).toBe('enrolled');
  expect(after.children[0].converted_child_id).toBeTruthy();
});
