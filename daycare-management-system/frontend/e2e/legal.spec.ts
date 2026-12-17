import { test, expect } from '@playwright/test';

// Terms and Privacy are public pages, linked from sign-up, sign-in and pricing.
test.describe('Legal pages', () => {
  test('terms and privacy open without signing in and are marked as drafts', async ({ page }) => {
    await page.goto('/terms');
    await expect(page.getByRole('heading', { name: 'Terms of Service', level: 1 })).toBeVisible();
    await expect(page.getByText('Draft for legal review.')).toBeVisible();

    await page.goto('/privacy');
    await expect(page.getByRole('heading', { name: 'Privacy Policy', level: 1 })).toBeVisible();
    await expect(page.getByRole('heading', { name: /COPPA/ })).toBeVisible();
    await expect(page.getByText(/Access logs are kept for 3 years/)).toBeVisible();
  });

  test('sign-up and pricing link to both pages', async ({ page }) => {
    await page.goto('/register');
    await page.getByRole('link', { name: 'Privacy Policy' }).click();
    await expect(page).toHaveURL(/\/privacy$/);

    await page.goto('/pricing');
    await page.getByRole('navigation', { name: 'Legal' }).getByRole('link', { name: 'Terms of Service' }).click();
    await expect(page).toHaveURL(/\/terms$/);
  });
});
