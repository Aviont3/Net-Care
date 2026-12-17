// Renders icon-src/icon.svg into the PNG icon set in public/icons.
//   npm run icons
// Uses the Chromium that @playwright/test already installs for the E2E tests.
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { dirname, join } from 'node:path';
import { chromium } from '@playwright/test';

const root = join(dirname(fileURLToPath(import.meta.url)), '..');
const svg = readFileSync(join(root, 'icon-src/icon.svg'), 'utf8');
// Maskable: square full-bleed backdrop; launchers crop it to their own shape.
const maskable = svg.replace('rx="112"', 'rx="0"');

const targets = [
  { file: 'icon-192.png', size: 192, src: svg },
  { file: 'icon-512.png', size: 512, src: svg },
  { file: 'maskable-512.png', size: 512, src: maskable },
  // iOS adds its own rounded corners and ignores transparency.
  { file: 'apple-touch-icon.png', size: 180, src: maskable },
  { file: 'favicon-32.png', size: 32, src: svg },
];

const browser = await chromium.launch(process.env.CHROMIUM_PATH ? { executablePath: process.env.CHROMIUM_PATH } : {});
const page = await browser.newPage();
for (const t of targets) {
  await page.setViewportSize({ width: t.size, height: t.size });
  const html = `<html><body style="margin:0;background:transparent">${t.src.replace('<svg ', `<svg width="${t.size}" height="${t.size}" `)}</body></html>`;
  await page.setContent(html);
  await page.locator('svg').screenshot({ path: join(root, 'public/icons', t.file), omitBackground: true });
  console.log('wrote', t.file);
}
{
  // Keep a scalable copy for browsers that prefer SVG favicons.
  const { writeFileSync } = await import('node:fs');
  writeFileSync(join(root, 'public/icons/icon.svg'), svg);
}
await browser.close();
