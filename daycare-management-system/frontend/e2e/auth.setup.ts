import { test as setup, expect } from '@playwright/test';
import { authFile, type Role } from './accounts';
import { loginViaUi } from './helpers';

// Sign each role in once through the UI and save the session, so the specs
// start signed in instead of logging in before every test.
const HOME: Record<Role, RegExp> = {
  admin: /\/dashboard$/,
  staff: /\/dashboard$/,
  parentA: /\/parent$/,
  parentB: /\/parent$/,
  parentC: /\/parent$/,
};

for (const role of Object.keys(HOME) as Role[]) {
  setup(`sign in as ${role}`, async ({ page }) => {
    await loginViaUi(page, role);
    await expect(page).toHaveURL(HOME[role]);
    await page.context().storageState({ path: authFile(role) });
  });
}
