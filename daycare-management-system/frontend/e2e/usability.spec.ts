import { test, expect, devices, type Page } from '@playwright/test';
import { ACCOUNTS, authFile, FAMILY_A } from './accounts';
import { API_URL } from './env';
import { apiToken } from './helpers';

const NEW_PASSWORD = 'blue tractor picnic';
const kid = `${FAMILY_A.child.first} ${FAMILY_A.child.last}`;

async function signIn(page: Page, email: string, password: string) {
  await page.getByLabel('Email Address').fill(email);
  await page.getByLabel('Password', { exact: true }).fill(password);
  await page.getByRole('button', { name: 'Sign in' }).click();
}

test.describe('staff', () => {
  test.use({ storageState: authFile('staff') });

  test('a rejected access token is renewed without signing out', async ({ page, request }) => {
    const login = await request.post(`${API_URL}/api/v1/auth/login`, { data: ACCOUNTS.staff });
    const { refresh_token } = await login.json();
    await page.addInitScript(token => {
      if (sessionStorage.getItem('seeded')) return;
      sessionStorage.setItem('seeded', '1');
      localStorage.setItem('access_token', 'expired');
      localStorage.setItem('refresh_token', token);
    }, refresh_token);
    let renewals = 0;
    page.on('request', r => { if (r.url().endsWith('/auth/refresh')) renewals += 1; });
    await page.goto('/children');
    await expect(page.getByRole('button', { name: kid })).toBeVisible();
    await expect(page).toHaveURL(/\/children$/);
    expect(renewals).toBe(1); // one renewal shared by every request on the page
  });

  test('child profile shows the parent and takes a new emergency contact', async ({ page }) => {
    await page.goto('/children');
    await page.getByRole('button', { name: kid }).click();
    const profile = page.getByRole('dialog', { name: kid });
    await profile.getByRole('button', { name: /^Parents \([1-9]/ }).click();
    await expect(profile.getByRole('heading', { name: FAMILY_A.parent })).toBeVisible();
    await profile.getByRole('button', { name: /^Emergency Contacts/ }).click();
    await profile.getByRole('button', { name: '+ Add emergency contact' }).click();
    await profile.getByLabel('Full name').fill('Gran Anderson');
    await profile.getByLabel('Relationship').fill('Grandmother');
    await profile.getByLabel('Phone', { exact: true }).fill('312-555-0177');
    await profile.getByRole('button', { name: 'Save' }).click();
    await expect(profile.getByRole('link', { name: '312-555-0177' })).toBeVisible();
  });

  test('check a child in and out from Attendance', async ({ page, request }) => {
    const headers = { Authorization: `Bearer ${await apiToken(request, 'staff')}` };
    const adminHeaders = { Authorization: `Bearer ${await apiToken(request, 'admin')}` };
    const added = await request.post(`${API_URL}/api/v1/children/`, {
      headers, data: { first_name: 'Attie', last_name: 'Dance', date_of_birth: '2023-03-01', enrollment_date: '2026-01-05' },
    });
    expect(added.ok()).toBeTruthy();
    const child = await added.json();
    const parent = await request.post(`${API_URL}/api/v1/parents/`, {
      headers, data: { first_name: 'Dan', last_name: 'Dance', phone_primary: '312-555-0199' },
    });
    expect(parent.ok()).toBeTruthy();
    const linked = await request.post(`${API_URL}/api/v1/parents/relationships/`, {
      headers: adminHeaders,
      data: { child_id: child.id, parent_id: (await parent.json()).id, relationship_type: 'father', can_pickup: true, has_custody: true },
    });
    expect(linked.ok()).toBeTruthy();
    await page.goto('/attendance');
    await page.getByRole('button', { name: 'Check in Attie Dance' }).click();
    await page.getByRole('button', { name: 'Check out Attie Dance' }).click();
    const dialog = page.getByRole('dialog', { name: 'Who is picking up Attie?' });
    await expect(dialog.getByRole('button', { name: 'Someone else' })).toBeVisible();
    await dialog.getByRole('button', { name: 'Dan Dance' }).click();
    await page.getByRole('button', { name: 'Type your initials instead' }).click();
    await page.getByLabel('Type your initials').fill('DD');
    await page.getByRole('button', { name: 'Check out Attie', exact: true }).click();
    await page.getByRole('button', { name: 'Done' }).click();
    await expect(page.getByRole('listitem').filter({ hasText: 'Attie Dance' })).toContainText('Left at');
    await page.getByRole('button', { name: 'Week' }).click();
    await expect(page.getByRole('row').filter({ hasText: 'Attie Dance' })).toBeVisible();
  });

  test.describe('on a phone', () => {
    const { viewport, userAgent, isMobile, hasTouch } = devices['iPhone 13'];
    test.use({ viewport, userAgent, isMobile, hasTouch });

    for (const path of ['/dashboard', '/children', '/attendance', '/attendance?view=week', '/calendar', '/activities', '/parents', '/medications', '/incidents', '/messages']) {
      test(`${path} fits the screen`, async ({ page }) => {
        await page.goto(path);
        await page.waitForLoadState('networkidle');
        const extra = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
        expect(extra).toBe(0);
      });
    }

    test('the Add Child buttons are not covered', async ({ page }) => {
      await page.goto('/children');
      await page.getByRole('button', { name: 'Add Child' }).click();
      // A trial click fails if anything sits on top of the button.
      await page.getByRole('dialog').getByRole('button', { name: 'Cancel' }).click({ trial: true });
    });
  });
});

test.describe('account links', () => {
  test.use({ storageState: authFile('admin') });

  test('admin adds a staff member, who picks a password and signs in', async ({ page, browser }) => {
    await page.goto('/settings');
    const card = page.getByRole('region', { name: 'Staff accounts' });
    await card.getByRole('button', { name: 'Add staff' }).click();
    await card.getByLabel('First name').fill('Tess');
    await card.getByLabel('Last name').fill('Teacher');
    await card.getByLabel('Email').fill('tess@e2e.example.com');
    await card.getByRole('button', { name: 'Add and get link' }).click();
    const link = await page.getByRole('dialog').getByLabel('Link').inputValue();

    const tess = await (await browser.newContext()).newPage();
    await tess.goto(link);
    await expect(tess).toHaveURL(/\/reset-password$/); // the secret leaves the address bar
    await tess.getByLabel('New password').fill(NEW_PASSWORD);
    await tess.getByRole('button', { name: 'Save password' }).click();
    await tess.getByRole('link', { name: 'Sign in' }).click();
    await signIn(tess, 'tess@e2e.example.com', NEW_PASSWORD);
    await expect(tess).toHaveURL(/\/dashboard$/);
  });

  test('admin invites a new parent, who opens their portal account', async ({ page, browser }) => {
    await page.goto('/parents');
    await page.getByRole('button', { name: 'Add parent' }).click();
    const form = page.getByRole('dialog', { name: 'Add parent' });
    await form.getByLabel('First name').fill('Ivy');
    await form.getByLabel('Last name').fill('Invited');
    await form.getByLabel('Email').fill('ivy@e2e.example.com');
    await form.getByLabel('Phone', { exact: false }).first().fill('312-555-0188');
    await form.getByRole('button', { name: 'Add parent' }).click();
    await page.getByRole('group', { name: 'Actions for Ivy Invited' }).getByRole('button', { name: 'Invite' }).click();
    const link = await page.getByRole('dialog').getByLabel('Link').inputValue();

    const ivy = await (await browser.newContext()).newPage();
    await ivy.goto(link);
    await ivy.getByLabel('New password').fill(NEW_PASSWORD);
    await ivy.getByRole('button', { name: 'Create account' }).click();
    await ivy.getByRole('link', { name: 'Sign in' }).click();
    await signIn(ivy, 'ivy@e2e.example.com', NEW_PASSWORD);
    await expect(ivy).toHaveURL(/\/parent$/);
  });
});

test('forgot password says who to ask when email is off', async ({ page }) => {
  await page.goto('/login');
  await page.getByRole('link', { name: 'Forgot password?' }).click();
  await expect(page.getByRole('heading', { name: 'Forgot your password?' })).toBeVisible();
  await page.getByLabel('Email', { exact: true }).fill(ACCOUNTS.staff.email);
  await page.getByRole('button', { name: 'Send link' }).click();
  await expect(page.getByRole('heading', { name: 'Ask your center for a link' })).toBeVisible();
});
