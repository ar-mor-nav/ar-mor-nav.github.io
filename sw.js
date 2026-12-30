// Ar Mor – fonctionnement hors ligne
// Page et données : réseau d'abord, sinon la dernière version gardée. Tuiles de fond : gardées après le premier affichage.
const VERSION = 'ar-mor-109';
const STATIQUE = 'ar-mor-statique-8';   // tuiles de fond et atlas : gardés d'une version à l'autre
const BASE = ['./', 'index.html', 'manifest.json', 'icone-192.png', 'icone-512.png'];
self.addEventListener('install', e => { e.waitUntil(caches.open(VERSION).then(c => c.addAll(BASE)).then(() => self.skipWaiting())); });
self.addEventListener('activate', e => { e.waitUntil(caches.keys().then(k => Promise.all(k.filter(n => n !== VERSION && n !== STATIQUE).map(n => caches.delete(n)))).then(() => self.clients.claim())); });
self.addEventListener('fetch', e => {
  const req = e.request;
  if (req.method !== 'GET') return;
  const url = new URL(req.url);
  const memeSite = url.origin === location.origin;
  const tuile = memeSite && (url.pathname.includes('/tiles/') || url.pathname.endsWith('.bin'));
  const meteo = /open-meteo\.com$/.test(url.hostname);
  if (tuile) {
    e.respondWith(caches.match(req).then(r => r || fetch(req).then(res => { if (res.ok) { const c = res.clone(); caches.open(STATIQUE).then(x => x.put(req, c)); } return res; })));
  } else if (memeSite || meteo) {
    // no-cache : on revalide toujours auprès du serveur (sinon le navigateur peut resservir une ancienne page pendant 10 min)
    e.respondWith(fetch(memeSite ? new Request(url.href, {cache:'no-cache', credentials:'same-origin'}) : req).then(res => { if (res.ok) { const c = res.clone(); caches.open(VERSION).then(x => x.put(req, c)); } return res; })
      .catch(() => caches.match(req, {ignoreSearch: true})));
  }
});
