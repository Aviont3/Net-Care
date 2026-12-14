/**
 * Registers the service worker (public/sw.js) so the app can be installed to
 * the home screen. Production builds only: in dev it would cache Vite's
 * modules and hide changes.
 */
export function registerServiceWorker() {
  if (!import.meta.env.PROD || !('serviceWorker' in navigator)) return;
  window.addEventListener('load', () => {
    navigator.serviceWorker.register('/sw.js').catch(err => {
      console.warn('Service worker registration failed', err);
    });
  });
}
