'use strict';

const scope = self.registration.scope;
const prefix = `ow-shell:${scope}:`;
const shell = prefix + '2';
const resources = ['manifest.webmanifest', 'icon-192.png', 'icon-512.png', 'maskable-512.png'];

self.addEventListener('install', event => {
  event.waitUntil((async () => {
    const cache = await caches.open(shell);
    await cache.addAll(['', ...resources].map(path => new Request(scope + path, {cache:'reload'})));
    await self.skipWaiting();
  })());
});

self.addEventListener('activate', event => {
  event.waitUntil((async () => {
    for (const name of await caches.keys()) {
      if (name.startsWith(prefix) && name !== shell) await caches.delete(name);
    }
    await self.clients.claim();
  })());
});

async function networkFirst(request, key) {
  const cache = await caches.open(shell);
  let response;
  try {
    response = await fetch(request, {cache:'no-cache'});
  } catch (error) {
    const saved = await cache.match(key);
    if (saved) return saved;
    throw error;
  }
  if (!response.ok) return await cache.match(key) || response;
  if (!response.redirected) {
    try {
      await cache.put(key, response.clone());
    } catch (error) {
      console.warn('无法更新离线资源', error);
    }
  }
  return response;
}

self.addEventListener('fetch', event => {
  const request = event.request;
  if (request.method !== 'GET') return;
  const url = new URL(request.url);
  const path = url.origin + url.pathname;
  if (request.mode === 'navigate' && (path === scope || path === scope + 'index.html')) {
    event.respondWith(networkFirst(request, scope));
  } else if (resources.some(file => path === scope + file)) {
    event.respondWith(networkFirst(request, path));
  }
});
