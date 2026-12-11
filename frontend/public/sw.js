// PriceBasket service worker: makes the app installable and usable offline.
// - App shell (HTML) is network-first, falling back to the cached copy when offline.
// - Built assets (/assets/*, images, icons) are cache-first: their file names change on every build.
// - Public price-comparison GETs (/api/compare/*) are network-first with a cached fallback, so the
//   last results you looked at still show offline. Nothing else from the API (login, cart, orders,
//   dashboards) is ever cached.
const VERSION = 'pb-v1'
const SHELL = `${VERSION}-shell`
const RUNTIME = `${VERSION}-runtime`
const API = `${VERSION}-api`
const scope = self.registration.scope // e.g. https://user.github.io/pricebasket/

self.addEventListener('install', (event) => {
  event.waitUntil(caches.open(SHELL).then((cache) => cache.addAll([scope, `${scope}manifest.webmanifest`])))
  self.skipWaiting()
})

self.addEventListener('activate', (event) => {
  event.waitUntil(
    caches
      .keys()
      .then((keys) => Promise.all(keys.filter((k) => !k.startsWith(VERSION)).map((k) => caches.delete(k))))
      .then(() => self.clients.claim()),
  )
})

async function networkFirst(request, cacheName, fallbackUrl) {
  const cache = await caches.open(cacheName)
  try {
    const response = await fetch(request)
    if (response.ok) cache.put(fallbackUrl || request, response.clone())
    return response
  } catch (error) {
    const cached = await cache.match(fallbackUrl || request)
    if (cached) return cached
    throw error
  }
}

async function cacheFirst(request) {
  const cached = await caches.match(request)
  if (cached) return cached
  const response = await fetch(request)
  if (response.ok) (await caches.open(RUNTIME)).put(request, response.clone())
  return response
}

self.addEventListener('fetch', (event) => {
  const { request } = event
  if (request.method !== 'GET') return
  const url = new URL(request.url)

  if (url.pathname.includes('/api/')) {
    // only public comparison data; requests carrying a login token are never cached
    if (url.pathname.includes('/api/compare/') && !request.headers.has('Authorization')) {
      event.respondWith(networkFirst(request, API))
    }
    return
  }
  if (!request.url.startsWith(scope)) return
  if (request.mode === 'navigate') {
    event.respondWith(networkFirst(request, SHELL, scope)) // every SPA route uses the same index.html
    return
  }
  event.respondWith(cacheFirst(request))
})
