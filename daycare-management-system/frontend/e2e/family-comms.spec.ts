import { test, expect, type Browser } from '@playwright/test';
import { authFile, FAMILY_A, type Role } from './accounts';

/** A weekday two to three weeks out, so these tests never touch today's attendance. */
function futureWeekday(): { iso: string; year: number; month: number } {
  const d = new Date();
  d.setDate(d.getDate() + 17);
  while (d.getDay() === 0 || d.getDay() === 6) d.setDate(d.getDate() + 1);
  const iso = `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
  return { iso, year: d.getFullYear(), month: d.getMonth() + 1 };
}

async function pageAs(browser: Browser, role: Role) {
  const context = await browser.newContext({ storageState: authFile(role), serviceWorkers: 'block' });
  return { context, page: await context.newPage() };
}

const MONTHS = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December'];

test.describe('Staff calendar', () => {
  test.use({ storageState: authFile('staff') });

  test('loads the month and switches to week view', async ({ page }) => {
    const now = new Date();
    await page.goto('/calendar');
    await expect(page.getByRole('heading', { name: `${MONTHS[now.getMonth()]} ${now.getFullYear()}` })).toBeVisible();
    // The grid renders (it used to crash on the month response).
    const todayIso = `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, '0')}-${String(now.getDate()).padStart(2, '0')}`;
    await expect(page.getByTestId(`calendar-day-${todayIso}`)).toBeVisible();
    await page.getByRole('button', { name: 'Week', exact: true }).click();
    await expect(page.locator('[data-testid^="calendar-day-"]')).toHaveCount(7);
    await expect(page.getByTestId(`calendar-day-${todayIso}`)).toBeVisible();
  });
});

test('admin adds a closure and the parent sees the alert and the calendar entry', async ({ browser }) => {
  const day = futureWeekday();
  const title = `Staff training day ${day.iso}`;

  const admin = await pageAs(browser, 'admin');
  await admin.page.goto('/calendar');
  await admin.page.getByRole('button', { name: '+ Add event' }).click();
  const dialog = admin.page.getByRole('dialog', { name: 'Add calendar event' });
  await dialog.getByLabel('Title', { exact: true }).fill(title);
  await dialog.getByLabel('Type', { exact: true }).selectOption('closure');
  await dialog.getByLabel('From', { exact: true }).fill(day.iso);
  await dialog.getByLabel('To', { exact: true }).fill(day.iso);
  await dialog.getByRole('button', { name: 'Add to calendar' }).click();
  await expect(admin.page.getByRole('status')).toContainText('Parents got an alert');
  await admin.context.close();

  const parent = await pageAs(browser, 'parentA');
  await parent.page.goto('/parent');
  const alert = parent.page.getByTestId('parent-alert').filter({ hasText: title });
  await expect(alert).toBeVisible();
  await expect(alert).toContainText('We will be closed');
  await alert.getByRole('button', { name: 'Got it' }).click();
  await expect(alert.getByRole('button', { name: 'Got it' })).toHaveCount(0);

  await parent.page.getByRole('tab', { name: /Calendar/ }).click();
  const now = new Date();
  const monthsAhead = (day.year - now.getFullYear()) * 12 + (day.month - (now.getMonth() + 1));
  for (let i = 0; i < monthsAhead; i++) await parent.page.getByRole('button', { name: 'Next month' }).click();
  await parent.page.getByTestId(`parent-day-${day.iso}`).click();
  await expect(parent.page.getByTestId('parent-day-detail')).toContainText(title);
  await parent.context.close();
});

test('parent reports an absence and staff see it on the calendar', async ({ browser }) => {
  const day = futureWeekday();
  const parent = await pageAs(browser, 'parentA');
  await parent.page.goto('/parent');
  await parent.page.getByRole('button', { name: 'Report an absence' }).click();
  const form = parent.page.getByRole('dialog', { name: 'Report an absence' });
  // Pick the day after the closure so the two tests don't overlap.
  const next = new Date(day.iso + 'T12:00:00');
  next.setDate(next.getDate() + 1);
  while (next.getDay() === 0 || next.getDay() === 6) next.setDate(next.getDate() + 1);
  const outIso = `${next.getFullYear()}-${String(next.getMonth() + 1).padStart(2, '0')}-${String(next.getDate()).padStart(2, '0')}`;
  await form.getByLabel('First day out').fill(outIso);
  await form.getByLabel('Last day out').fill(outIso);
  await form.getByLabel('Reason').selectOption('appointment');
  await form.getByLabel('Note (optional)').fill('Dentist');
  await form.getByRole('button', { name: 'Let the center know' }).click();
  await expect(parent.page.getByRole('status')).toContainText('The center knows');
  await expect(parent.page.getByTestId('upcoming-absence').filter({ hasText: 'Dentist' })).toBeVisible();
  await parent.context.close();

  const staff = await pageAs(browser, 'staff');
  await staff.page.goto('/calendar');
  const now = new Date();
  const monthsAhead = (next.getFullYear() - now.getFullYear()) * 12 + (next.getMonth() - now.getMonth());
  for (let i = 0; i < monthsAhead; i++) await staff.page.getByRole('button', { name: 'Next', exact: true }).click();
  await staff.page.getByTestId(`calendar-day-${outIso}`).click();
  await expect(staff.page.getByText(`${FAMILY_A.child.first} ${FAMILY_A.child.last}`)).toBeVisible();
  await expect(staff.page.getByText('Dentist')).toBeVisible();
  await staff.context.close();
});

test('parent messages the center and staff reply', async ({ browser }) => {
  const subject = `Pickup change ${Date.now()}`;
  const parent = await pageAs(browser, 'parentA');
  await parent.page.goto('/parent');
  await parent.page.getByRole('tab', { name: /Messages/ }).click();
  await parent.page.getByRole('button', { name: 'New message' }).click();
  await parent.page.getByLabel('Subject', { exact: true }).fill(subject);
  await parent.page.getByLabel('Message', { exact: true }).fill('Grandma will pick up today at 4.');
  await parent.page.getByRole('button', { name: 'Send' }).click();
  await expect(parent.page.getByTestId('conversation')).toContainText('Grandma will pick up today at 4.');

  const staff = await pageAs(browser, 'staff');
  await staff.page.goto('/messages');
  await staff.page.getByTestId('inbox-list').getByText(subject).click();
  await expect(staff.page.getByTestId('conversation')).toContainText('Grandma will pick up');
  await staff.page.getByLabel('Write a reply').fill('Thanks, we have it noted.');
  await staff.page.getByRole('button', { name: 'Send' }).click();
  await expect(staff.page.getByTestId('conversation')).toContainText('Thanks, we have it noted.');
  await staff.context.close();

  await parent.page.getByRole('button', { name: 'Back to messages' }).click();
  await parent.page.getByTestId('parent-threads').getByText(subject).click();
  await expect(parent.page.getByTestId('conversation')).toContainText('Thanks, we have it noted.');
  await parent.context.close();
});
