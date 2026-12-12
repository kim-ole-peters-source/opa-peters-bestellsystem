const CACHE_NAME = 'opa-peters-bestellung-v89-ap05-nachbesserung';
const STATIC_ASSETS = [
  '/',
  '/login',
  '/static/style.css',
  '/static/design.css',
  '/static/app.js',
  '/static/suche.js',
  '/static/shop.js',
  '/static/verwaltung.js',
  '/static/icons/opa-peters-logo.png',
  '/static/icons/brand-logo.png',
  '/static/icons/icon-192.png',
  '/static/icons/icon-512.png',
  '/manifest.json'
];

self.addEventListener('install', event => {
  event.waitUntil(caches.open(CACHE_NAME).then(cache => cache.addAll(STATIC_ASSETS)).catch(() => null));
  self.skipWaiting();
});

self.addEventListener('activate', event => {
  event.waitUntil(
    caches.keys().then(keys => Promise.all(keys.filter(key => key !== CACHE_NAME).map(key => caches.delete(key))))
  );
  self.clients.claim();
});

self.addEventListener('fetch', event => {
  const request = event.request;
  if (request.method !== 'GET') return;
  event.respondWith(
    fetch(request).then(response => {
      const copy = response.clone();
      caches.open(CACHE_NAME).then(cache => cache.put(request, copy)).catch(() => null);
      return response;
    }).catch(() => caches.match(request).then(cached => {
      if (cached) return cached;
      /* Nur für Seitenaufrufe die Login-Seite zeigen. Für Skripte, CSS oder
         Bilder wäre HTML als Antwort schlimmer als ein Fehler: das Skript
         bricht dann mit einem Syntaxfehler ab und die Seite ist halb tot. */
      if (request.mode === 'navigate') return caches.match('/login');
      return new Response('', { status: 504, statusText: 'offline' });
    }))
  );
});

self.addEventListener('push', event => {
  let payload = {};
  try {
    payload = event.data ? event.data.json() : {};
  } catch (error) {
    payload = { title: 'Neue Benachrichtigung', body: event.data ? event.data.text() : '' };
  }
  const title = payload.title || 'Opa Peters';
  const options = {
    body: payload.body || '',
    icon: payload.icon || '/static/icons/icon-192.png',
    badge: payload.badge || '/static/icons/icon-192.png',
    tag: payload.tag || 'opa-peters-push',
    renotify: true,
    data: { url: payload.url || '/' }
  };
  event.waitUntil(self.registration.showNotification(title, options));
});

self.addEventListener('notificationclick', event => {
  event.notification.close();
  const targetUrl = event.notification.data && event.notification.data.url ? event.notification.data.url : '/';
  event.waitUntil(
    clients.matchAll({ type: 'window', includeUncontrolled: true }).then(clientList => {
      for (const client of clientList) {
        if ('focus' in client) {
          client.navigate(targetUrl);
          return client.focus();
        }
      }
      if (clients.openWindow) return clients.openWindow(targetUrl);
      return null;
    })
  );
});
