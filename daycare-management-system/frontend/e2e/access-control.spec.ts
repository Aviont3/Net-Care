import { test, expect } from '@playwright/test';
import { authFile, FAMILY_B } from './accounts';
import { API_URL } from './env';
import { apiToken } from './helpers';

test.describe('Parents stay in the parent portal', () => {
  test.use({ storageState: authFile('parentA') });

  for (const path of ['/dashboard', '/children', '/attendance', '/cacfp', '/settings', '/enroll']) {
    test(`a parent opening ${path} is sent to /parent`, async ({ page }) => {
      await page.goto(path);
      await expect(page).toHaveURL(/\/parent$/);
    });
  }

  test('a parent only sees their own child', async ({ page }) => {
    await page.goto('/parent');
    await expect(page.getByText('Ava').first()).toBeVisible();
    await expect(page.getByText(FAMILY_B.child.first)).toHaveCount(0);
  });
});

test.describe('Admin-only pages', () => {
  test.use({ storageState: authFile('staff') });

  test('staff (non-admin) opening Settings are sent to the dashboard', async ({ page }) => {
    await page.goto('/settings');
    await expect(page).toHaveURL(/\/dashboard$/);
  });
});

test.describe('API refuses cross-family and staff-only reads', () => {
  test("parent A cannot read parent B's child", async ({ request }) => {
    const tokenA = await apiToken(request, 'parentA');
    const tokenB = await apiToken(request, 'parentB');

    const mine = await request.get(`${API_URL}/api/v1/parent/children`, {
      headers: { Authorization: `Bearer ${tokenB}` },
    });
    expect(mine.ok()).toBeTruthy();
    const benId = (await mine.json()).find((c: { first_name: string }) => c.first_name === 'Ben').id;

    for (const path of [`/api/v1/parent/children/${benId}/reports`, `/api/v1/parent/children/${benId}/attendance`]) {
      const res = await request.get(`${API_URL}${path}`, { headers: { Authorization: `Bearer ${tokenA}` } });
      expect([403, 404], `${path} returned ${res.status()}`).toContain(res.status());
    }
  });

  test('a parent token cannot list all children', async ({ request }) => {
    const token = await apiToken(request, 'parentA');
    const res = await request.get(`${API_URL}/api/v1/children/`, { headers: { Authorization: `Bearer ${token}` } });
    expect(res.status()).toBe(403);
  });
});
