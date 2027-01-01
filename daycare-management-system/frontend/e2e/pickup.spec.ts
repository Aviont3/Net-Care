import { test, expect, type Browser, type Page } from '@playwright/test';
import { ACCOUNTS, authFile, FAMILY_C } from './accounts';
import { API_URL } from './env';
import { apiToken } from './helpers';

const PHONE = { viewport: { width: 390, height: 844 }, timezoneId: 'America/Chicago' };

// The API uses the center's Chicago day. Keep this file on that day so a
// pickup code signed after UTC midnight is still valid "today".
test.use({ timezoneId: 'America/Chicago' });

async function parentPhone(browser: Browser): Promise<Page> {
  const ctx = await browser.newContext({ ...PHONE, storageState: authFile('parentC') });
  const page = await ctx.newPage();
  await page.goto('/parent');
  return page;
}

async function kiosk(browser: Browser): Promise<Page> {
  const ctx = await browser.newContext({ viewport: { width: 1024, height: 1366 }, timezoneId: 'America/Chicago', storageState: authFile('staff') });
  const page = await ctx.newPage();
  await page.goto('/kiosk');
  return page;
}

async function drawSignature(page: Page) {
  const box = page.getByRole('img', { name: /Signature box/ });
  await box.scrollIntoViewIfNeeded();
  const b = (await box.boundingBox())!;
  await page.mouse.move(b.x + b.width * 0.15, b.y + b.height * 0.6);
  await page.mouse.down();
  for (let i = 1; i <= 24; i++) {
    await page.mouse.move(b.x + b.width * (0.15 + i * 0.028), b.y + b.height * (0.5 + 0.25 * Math.sin(i * 1.1)));
  }
  await page.mouse.up();
}

const tile = (page: Page, first: string) =>
  page.getByRole('button').filter({ hasText: first }).filter({ hasText: /Tap to Check In|Checked In|Picked up/ });

async function staffChecks(page: Page, how = 'Car') {
  await page.getByLabel('I checked their photo ID').check();
  await page.getByLabel(how, { exact: true }).check();
}

/** Put a child back in the building: attendance allows one stay a day. */
async function freshCheckIn(page: Page, first: string) {
  const headers = { Authorization: `Bearer ${await apiToken(page.request, 'admin')}` };
  const kids = await (await page.request.get(`${API_URL}/api/v1/children/?page_size=100`, { headers })).json();
  const child = kids.children.find((c: { first_name: string }) => c.first_name === first);
  const today = await (await page.request.get(`${API_URL}/api/v1/attendance/today`, { headers })).json();
  const stay = today.find((a: { child_id: string }) => a.child_id === child.id);
  if (stay) {
    const removed = await page.request.delete(`${API_URL}/api/v1/attendance/${stay.id}`, { headers });
    if (removed.status() === 409) {
      const { execFileSync } = await import('child_process');
      const { DATABASE_URL } = await import('./env');
      execFileSync('psql', [DATABASE_URL, '-c', `DELETE FROM attendance_acknowledgments WHERE attendance_id = '${stay.id}'; DELETE FROM attendance WHERE id = '${stay.id}';`]);
    }
  }
  const r = await page.request.post(`${API_URL}/api/v1/attendance/check-in`, {
    headers, data: { child_id: child.id, check_in_time: '08:00:00', check_in_by_name: FAMILY_C.parent },
  });
  expect(r.ok()).toBeTruthy();
}

test('a parent signs ahead and the other person leaves with both children', async ({ browser, page }) => {
  await freshCheckIn(page, FAMILY_C.child.first);
  await freshCheckIn(page, FAMILY_C.sibling.first);

  const phone = await parentPhone(browser);
  await phone.getByRole('button', { name: 'Sign for a pickup' }).click();
  const form = phone.getByRole('dialog', { name: 'Sign for a pickup' });
  await form.getByLabel('Cody').check();
  await form.getByLabel('Cleo').check();
  await form.getByLabel(/Their full name/).fill('Rosa Diaz');
  await form.getByLabel('Relationship').fill('Aunt');
  await expect(form.getByRole('button', { name: 'Sign and approve' })).toBeDisabled();
  await drawSignature(phone);
  await form.getByRole('button', { name: 'Sign and approve' }).click();
  const pass = phone.getByTestId('pickup-pass').filter({ hasText: 'Rosa Diaz' });
  const code = (await pass.locator('strong').innerText()).trim();
  expect(code).toMatch(/^\d{6}$/);

  const desk = await kiosk(browser);
  await desk.getByRole('button', { name: 'I have a pickup code' }).click();
  await desk.getByRole('textbox', { name: 'Pickup code' }).fill(code);
  await desk.getByRole('button', { name: 'Continue' }).click();
  await expect(desk.getByRole('heading', { name: 'Pickup by Rosa Diaz' })).toBeVisible();
  await expect(desk.getByRole('img', { name: `Signature of ${FAMILY_C.parent}` })).toBeVisible();
  const release = desk.getByRole('button', { name: 'Release to Rosa Diaz' });
  await expect(release).toBeDisabled();
  await staffChecks(desk);
  await release.click();
  await desk.getByRole('button', { name: 'Type your initials instead' }).click();
  await desk.getByLabel('Type your initials').fill('RD');
  await desk.getByRole('button', { name: 'Check out children' }).click();
  await desk.getByRole('button', { name: 'Done' }).click();
  await expect(tile(desk, 'Cody')).toContainText('Picked up');
  await expect(tile(desk, 'Cleo')).toContainText('Picked up');

  // The signature and the release are in the child's file.
  const admin = await (await browser.newContext({ storageState: authFile('admin') })).newPage();
  await admin.goto('/children');
  await admin.getByRole('button', { name: 'Cody Cruz' }).filter({ visible: true }).click();
  await admin.getByRole('button', { name: /Authorized Pickups/ }).click();
  const record = admin.getByRole('region', { name: 'Signed pickups' });
  await expect(record).toContainText('Rosa Diaz (Aunt)');
  await expect(record).toContainText('Photo ID checked');
});

test('the front desk asks and the parent signs from their phone', async ({ browser, page }) => {
  await freshCheckIn(page, 'Cody');
  const desk = await kiosk(browser);
  await tile(desk, 'Cody').click();
  await desk.getByRole('button', { name: 'Someone else' }).click();
  await desk.getByRole('button', { name: 'No code? Ask the parent now' }).click();
  await desk.getByLabel(/Full name of the person/).fill('Marcus Hill');
  await desk.getByRole('button', { name: 'Ask the parent to sign' }).click();
  await expect(desk.getByRole('status')).toContainText(FAMILY_C.parent);

  const phone = await parentPhone(browser);
  const request = phone.getByRole('alert', { name: 'Pickup request' });
  await expect(request).toContainText('Marcus Hill is here to pick up Cody');
  await drawSignature(phone);
  await request.getByRole('button', { name: 'Approve pickup' }).click();
  await expect(request).toBeHidden();

  await expect(desk.getByRole('heading', { name: 'Pickup by Marcus Hill' })).toBeVisible();
  await staffChecks(desk, 'On foot');
  await desk.getByRole('button', { name: 'Release to Marcus Hill' }).click();
  await desk.getByRole('button', { name: 'Type your initials instead' }).click();
  await desk.getByLabel('Type your initials').fill('MH');
  await desk.getByRole('button', { name: 'Check out Cody' }).click();
  await desk.getByRole('button', { name: 'Done' }).click();
  await expect(tile(desk, 'Cody')).toContainText('Picked up');
});

test('a parent can say no, and paper permission needs the staff password', async ({ browser, page }) => {
  await freshCheckIn(page, 'Cody');
  const desk = await kiosk(browser);
  const askFor = async (name: string) => {
    await desk.getByLabel(/Full name of the person/).fill(name);
    await desk.getByRole('button', { name: 'Ask the parent to sign' }).click();
    await expect(desk.getByRole('status')).toBeVisible();
  };
  await tile(desk, 'Cody').click();
  await desk.getByRole('button', { name: 'Someone else' }).click();
  await desk.getByRole('button', { name: 'No code? Ask the parent now' }).click();
  await askFor('Pat Stranger');

  const phone = await parentPhone(browser);
  await phone.getByRole('button', { name: 'Do not release' }).click();
  await expect(desk.getByRole('alert')).toContainText('The parent said no');

  await askFor('Nora Lane');
  await desk.getByRole('button', { name: 'Staff: use written permission on paper' }).click();
  await desk.getByLabel('What did the parent give you?').fill('Signed note brought at drop-off');
  await staffChecks(desk);
  await desk.getByLabel('Photo of the signed paper note').setInputFiles({ name: 'note.png', mimeType: 'image/png', buffer: Buffer.from('note') });
  await desk.getByLabel(/Password of the staff member/).fill('nope');
  await desk.getByRole('button', { name: 'Continue to initials' }).click();
  await desk.getByRole('button', { name: 'Type your initials instead' }).click();
  await desk.getByLabel('Type your initials').fill('NL');
  await desk.getByRole('button', { name: 'Check out Cody' }).click();
  await expect(desk.getByRole('alert')).toContainText('not right');
  await desk.getByRole('button', { name: 'Back to paper permission' }).click();
  await desk.getByLabel(/Password of the staff member/).fill(ACCOUNTS.staff.password);
  await desk.getByRole('button', { name: 'Continue to initials' }).click();
  await desk.getByRole('button', { name: 'Type your initials instead' }).click();
  await desk.getByLabel('Type your initials').fill('NL');
  await desk.getByRole('button', { name: 'Check out Cody' }).click();
  await desk.getByRole('button', { name: 'Done' }).click();
  await expect(tile(desk, 'Cody')).toContainText('Picked up');
});
