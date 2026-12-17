/*
 * Net Care service worker: makes the app installable and keeps the app shell
 * available on a flaky connection.
 *
 * Privacy rule: this worker caches ONLY static app files (HTML shell, hashed
 * JS/CSS bundles, icons). It never caches /api/ responses or uploaded media,
 * so no child or family data is stored on the device by the worker.
 *
 * Bump CACHE_VERSION to force every installed copy to drop its old cache.
 */
const CACHE_VERSION = 'v2'; // v2: new app icon
const CACHE = `netcare-shell-${CACHE_VERSION}`;
const OFFLINE_URL = '/offline.html';
const PRECACHE = ['/', OFFLINE_URL, '/manifest.webmanifest', '/icons/icon-192.png', '/icons/icon-512.png'];

self.addEventListener('install', event => {
  event.waitUntil(caches.open(CACHE).then(cache => cache.addAll(PRECACHE)));
  self.skipWaiting();
});

self.addEventListener('activate', event => {
  event.waitUntil(
    caches.keys()
      .then(keys => Promise.all(keys.filter(k => k.startsWith('netcare-shell-') && k !== CACHE).map(k => caches.delete(k))))
      .then(() => self.clients.claim()),
  );
});

const isStaticAsset = url =>
  url.pathname.startsWith('/assets/') || url.pathname.startsWith('/icons/') || url.pathname === '/manifest.webmanifest';

self.addEventListener('fetch', event => {
  const { request } = event;
  if (request.method !== 'GET') return;

  const url = new URL(request.url);
  // Same-origin only, and never API calls or uploads (child data).
  if (url.origin !== self.location.origin) return;
  if (url.pathname.startsWith('/api/') || url.pathname.startsWith('/uploads/')) return;

  // Page loads: network first so staff always get the latest build;
  // fall back to the cached shell, then to the offline page.
  if (request.mode === 'navigate') {
    event.respondWith(
      fetch(request)
        .then(response => {
          if (response.ok) {
            const copy = response.clone();
            caches.open(CACHE).then(cache => cache.put('/', copy));
          }
          return response;
        })
        .catch(async () => (await caches.match('/')) || (await caches.match(OFFLINE_URL))),
    );
    return;
  }

  // Hashed bundles and icons never change under the same URL: cache first.
  if (isStaticAsset(url)) {
    event.respondWith(
      caches.match(request).then(
        cached =>
          cached ||
          fetch(request).then(response => {
            if (response.ok) {
              const copy = response.clone();
              caches.open(CACHE).then(cache => cache.put(request, copy));
            }
            return response;
          }),
      ),
    );
  }
});

// Web push (#38): show a notification when the server sends one, and focus or
// open the app when it is tapped. The tag makes a newer push about the same
// thing (e.g. a child's check-in, then check-out) replace the older one.
self.addEventListener('push', event => {
  let data = {};
  try { data = event.data ? event.data.json() : {}; } catch { data = { body: event.data && event.data.text() }; }
  event.waitUntil(
    self.registration.showNotification(data.title || "Netta's Daycare", {
      body: data.body || '',
      icon: '/icons/icon-192.png',
      badge: '/icons/icon-192.png',
      data: { url: data.url || '/' },
      ...(data.tag ? { tag: data.tag, renotify: true } : {}),
    }),
  );
});

self.addEventListener('notificationclick', event => {
  event.notification.close();
  const target = (event.notification.data && event.notification.data.url) || '/';
  event.waitUntil(
    self.clients.matchAll({ type: 'window', includeUncontrolled: true }).then(clients => {
      for (const client of clients) {
        if ('focus' in client) { client.navigate(target); return client.focus(); }
      }
      return self.clients.openWindow(target);
    }),
  );
});
