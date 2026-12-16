import { test, expect, type Page } from '@playwright/test';
import { authFile } from './accounts';

test.use({ storageState: authFile('admin') });

// The E2E server has no Net Care Stripe keys, so the plan card is hidden.
// These tests stand in for the plan API to check the card and the banner.
const trial = {
  enabled: true,
  status: 'trialing',
  has_plan: false,
  plan: null,
  plan_name: null,
  interval: null,
  trial_ends_at: '2030-01-15T12:00:00',
  trial_days_left: 5,
  current_period_end: null,
  cancel_at_period_end: false,
  children_enrolled: 12,
  warning: null,
  banner: { tone: 'info', text: 'Your free trial ends in 5 days. Choose a plan in Settings to keep going.' },
  founding: { enabled: true, spots: 25, spots_left: 21, monthly: 19 },
  options: [
    { plan: 'founding', interval: 'month', name: 'Founding member (Home)', price: 19, included_children: 16, extra_child_price: null, estimated_total: 19, warning: null, current: false },
    { plan: 'home', interval: 'month', name: 'Home', price: 29, included_children: 16, extra_child_price: null, estimated_total: 29, warning: null, current: false },
    { plan: 'home', interval: 'year', name: 'Home', price: 290, included_children: 16, extra_child_price: null, estimated_total: 290, warning: null, current: false },
    { plan: 'center', interval: 'month', name: 'Center', price: 79, included_children: 40, extra_child_price: 1.5, estimated_total: 79, warning: null, current: false },
    { plan: 'center', interval: 'year', name: 'Center', price: 790, included_children: 40, extra_child_price: 15, estimated_total: 790, warning: null, current: false },
  ],
  trial_days: 30,
};

const active = {
  ...trial,
  status: 'active',
  has_plan: true,
  plan: 'home',
  plan_name: 'Home',
  interval: 'month',
  trial_days_left: null,
  current_period_end: '2030-02-01T00:00:00',
  banner: null,
  options: trial.options.map((o) => ({ ...o, current: o.plan === 'home' && o.interval === 'month' })),
};

async function mockPlan(page: Page, initial: object) {
  let state: object = initial;
  const calls: string[] = [];
  await page.route('**/api/v1/plan**', async (route) => {
    const url = new URL(route.request().url());
    const path = url.pathname.replace('/api/v1/plan', '') || '/';
    calls.push(`${route.request().method()} ${path}`);
    if (path === '/invoices') return route.fulfill({ json: { invoices: [] } });
    if (path === '/checkout') return route.fulfill({ json: { url: '/settings?plan=success', id: 'cs_1' } });
    if (path === '/cancel') state = { ...state, cancel_at_period_end: true };
    if (path === '/resume') state = { ...state, cancel_at_period_end: false };
    return route.fulfill({ json: state });
  });
  return calls;
}

test('trial: banner on admin pages and plan choices in Settings', async ({ page }) => {
  const calls = await mockPlan(page, trial);
  await page.goto('/children');
  await expect(page.getByText('Your free trial ends in 5 days.')).toBeVisible();

  await page.goto('/settings');
  await expect(page.getByRole('heading', { name: 'Your Net Care plan' })).toBeVisible();
  await expect(page.getByText(/5 days left/)).toBeVisible();
  await expect(page.getByText('21 of 25 spots left', { exact: false })).toBeVisible();
  await page.getByRole('button', { name: /Yearly/ }).click();
  await expect(page.getByText('$290')).toBeVisible();

  await page.getByRole('button', { name: 'Choose' }).first().click();
  await expect(page).toHaveURL(/plan=success/);
  expect(calls).toContain('POST /checkout');
});

test('cancel from Settings, then undo', async ({ page }) => {
  const calls = await mockPlan(page, active);
  await page.goto('/settings');
  await expect(page.getByText(/Next bill on February 1, 2030/)).toBeVisible();

  page.once('dialog', (d) => d.accept());
  await page.getByRole('button', { name: 'Cancel plan' }).click();
  await expect(page.getByText(/stays on until February 1, 2030, then stops/)).toBeVisible();
  expect(calls).toContain('POST /cancel');

  await page.getByRole('button', { name: 'Keep my plan' }).click();
  await expect(page.getByRole('button', { name: 'Cancel plan' })).toBeVisible();
});
