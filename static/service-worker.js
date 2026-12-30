const CACHE_NAME = 'opa-peters-bestellung-v120-heute-zuerst-kalenderleiste';
const STATIC_ASSETS = [
  '/login',
  '/static/style.css',
  '/static/design.css',
  '/static/app.js',
  '/static/suche.js',
  '/static/rezepte.js',
  '/static/bedienung.js',
  '/static/sammel.js',
  '/static/shop.js',
  '/static/verwaltung.js',
  '/static/globalsuche.js',
  '/static/push-geraete.js',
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

/* AP12 (Datenschutz): Nur öffentliche Programmdateien werden zwischengespeichert. Verwaltungsseiten, Schnittstellen (/api, /push) und alle
   anderen angemeldeten Seiten kommen immer frisch vom Server und landen nie im Cache des Geräts – sonst blieben Kunden-, Personal- und
   Buchhaltungsdaten nach dem Abmelden auf dem Gerät lesbar. */
function nurZwischenspeichern(url) {
  if (url.origin !== self.location.origin) return false;
  const p = url.pathname;
  return p.startsWith('/static/') || p === '/login' || p === '/manifest.json';
}

self.addEventListener('fetch', event => {
  const request = event.request;
  if (request.method !== 'GET') return;
  const url = new URL(request.url);
  if (!nurZwischenspeichern(url)) {
    event.respondWith(fetch(request).catch(() => {
      if (request.mode === 'navigate') return caches.match('/login').then(c => c || new Response('Keine Verbindung.', { status: 503, headers: { 'Content-Type': 'text/plain; charset=utf-8' } }));
      return new Response('', { status: 504, statusText: 'offline' });
    }));
    return;
  }
  event.respondWith(
    fetch(request).then(response => {
      if (response.ok) {
        const copy = response.clone();
        caches.open(CACHE_NAME).then(cache => cache.put(request, copy)).catch(() => null);
      }
      return response;
    }).catch(() => caches.match(request).then(cached => {
      if (cached) return cached;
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
    data: { url: (typeof payload.url === 'string' && payload.url.charAt(0) === '/' && payload.url.charAt(1) !== '/') ? payload.url : '/admin/benachrichtigungen' }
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
