import { expect, type APIRequestContext, type Page } from '@playwright/test';
import { ACCOUNTS, type Role } from './accounts';
import { API_URL } from './env';

/** Sign in through the real login form. */
export async function loginViaUi(page: Page, role: Role) {
  const { email, password } = ACCOUNTS[role];
  await page.goto('/login');
  await page.getByLabel('Email Address').fill(email);
  await page.getByLabel('Password', { exact: true }).fill(password);
  await page.getByRole('button', { name: /sign in/i }).click();
}

/** Get a bearer token straight from the API, for direct API checks. */
export async function apiToken(request: APIRequestContext, role: Role): Promise<string> {
  const res = await request.post(`${API_URL}/api/v1/auth/login`, { data: ACCOUNTS[role] });
  expect(res.ok(), `login as ${role} failed: ${res.status()}`).toBeTruthy();
  return (await res.json()).access_token;
}
