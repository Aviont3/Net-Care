import { test, expect, type Page } from '@playwright/test';
import QRCode from 'qrcode';
import { ACCOUNTS, authFile, FAMILY_A, FAMILY_B } from './accounts';

// The kiosk runs on a staff-signed-in tablet.
test.use({ storageState: authFile('staff') });

const childTile = (page: Page, first: string) =>
  page.getByRole('button').filter({ hasText: first }).filter({ hasText: /Tap to Check In|Checked In|Picked up/ });

test('manual check-in and check-out from the kiosk', async ({ page }) => {
  await page.goto('/kiosk');
  await page.getByPlaceholder('Search for a child').fill(FAMILY_A.child.first);
  const tile = childTile(page, FAMILY_A.child.first);
  await expect(tile).toContainText('Tap to Check In');

  await tile.click();
  await expect(page.getByText(`Confirm Check-In`)).toBeVisible();
  await page.getByRole('button', { name: 'Check In', exact: true }).click();
  await expect(tile).toContainText('Checked In');

  // Survives a reload: it was saved, not just changed on screen.
  await page.reload();
  await page.getByPlaceholder('Search for a child').fill(FAMILY_A.child.first);
  await expect(childTile(page, FAMILY_A.child.first)).toContainText('Checked In');

  await childTile(page, FAMILY_A.child.first).click();
  await page.getByRole('dialog', { name: `Who is picking up ${FAMILY_A.child.first}?` })
    .getByRole('button', { name: FAMILY_A.parent }).click();
  await page.getByRole('button', { name: 'Type your initials instead' }).click();
  await page.getByLabel('Type your initials').fill('AP');
  await page.getByRole('button', { name: `Check out ${FAMILY_A.child.first}` }).click();
  await page.getByRole('button', { name: 'Done' }).click();
  // The server allows one visit a day, so the tile can't be tapped again.
  await expect(childTile(page, FAMILY_A.child.first)).toContainText('Picked up');
  await expect(childTile(page, FAMILY_A.child.first)).toBeDisabled();
});

test('QR check-in: scanning a family code checks the child in and out', async ({ page }) => {
  // Stand in for the tablet camera: a video stream that shows family B's QR code.
  const qr = await QRCode.toDataURL(`NETCARE:${FAMILY_B.checkinCode}`, { width: 320, margin: 4 });
  await page.addInitScript((src: string) => {
    const fakeCamera = async () => {
      const img = new Image();
      img.src = src;
      await img.decode();
      const canvas = document.createElement('canvas');
      canvas.width = 640;
      canvas.height = 480;
      const ctx = canvas.getContext('2d')!;
      const draw = () => {
        ctx.fillStyle = '#fff';
        ctx.fillRect(0, 0, canvas.width, canvas.height);
        ctx.drawImage(img, 160, 80, 320, 320);
      };
      draw();
      setInterval(draw, 100);
      return canvas.captureStream(10);
    };
    Object.defineProperty(navigator, 'mediaDevices', {
      configurable: true,
      value: { getUserMedia: fakeCamera, enumerateDevices: async () => [] },
    });
  }, qr);

  await page.goto('/kiosk');
  await page.getByRole('button', { name: 'Scan QR code' }).click();
  const dialog = page.getByRole('dialog', { name: 'Scan QR code' });

  await expect(dialog.getByRole('heading', { name: `Hi, ${FAMILY_B.parent}` })).toBeVisible({ timeout: 15_000 });
  await expect(dialog).toContainText(FAMILY_B.child.first);

  await dialog.getByRole('button', { name: 'Check in' }).click();
  await expect(dialog.getByRole('button', { name: 'Check out' })).toBeVisible();

  await dialog.getByRole('button', { name: 'Check out' }).click();
  await dialog.getByRole('button', { name: 'Type your initials instead' }).click();
  await dialog.getByLabel('Type your initials').fill('QR');
  await dialog.getByRole('button', { name: /Check out / }).click();
  await expect(dialog.getByRole('button', { name: 'Picked up' })).toBeDisabled();

  await dialog.getByRole('button', { name: 'Done' }).click();
  await expect(dialog).toBeHidden();
});

test('leaving the kiosk needs the signed-in person\'s password', async ({ page }) => {
  await page.goto('/kiosk');
  await expect(page.getByPlaceholder('Search for a child')).toBeVisible();

  // Typing another address comes straight back to the kiosk.
  await page.goto('/dashboard');
  await expect(page).toHaveURL(/\/kiosk$/);

  await page.getByRole('button', { name: 'Exit kiosk', exact: true }).click();
  await page.locator('#passcode').fill('1234');
  await page.getByRole('button', { name: 'Exit Kiosk', exact: true }).click();
  await expect(page.getByText('That password is not right.')).toBeVisible();
  await expect(page).toHaveURL(/\/kiosk$/);

  await page.locator('#passcode').fill(ACCOUNTS.staff.password);
  await page.getByRole('button', { name: 'Exit Kiosk', exact: true }).click();
  await expect(page).toHaveURL(/\/dashboard$/);
});
