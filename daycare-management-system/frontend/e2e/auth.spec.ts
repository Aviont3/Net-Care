import { test, expect } from '@playwright/test';
import { loginViaUi } from './helpers';

test.describe('Sign in', () => {
  test('staff land on the dashboard', async ({ page }) => {
    await loginViaUi(page, 'staff');
    await expect(page).toHaveURL(/\/dashboard$/);
  });

  test('parents land on the parent portal', async ({ page }) => {
    await loginViaUi(page, 'parentA');
    await expect(page).toHaveURL(/\/parent$/);
  });

  test('a wrong password shows an error and stays on login', async ({ page }) => {
    await page.goto('/login');
    await page.getByLabel('Email Address').fill('staff@e2e.example.com');
    await page.getByLabel('Password', { exact: true }).fill('not-the-password');
    await page.getByRole('button', { name: /sign in/i }).click();
    await expect(page.locator('.bg-red-50')).toBeVisible();
    await expect(page).toHaveURL(/\/login$/);
  });

  test('signed-out visitors are sent to login', async ({ page }) => {
    await page.goto('/children');
    await expect(page).toHaveURL(/\/login$/);
  });
});
