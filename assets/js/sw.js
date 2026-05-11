/**
 * Kaduveti Farm — Service Worker (PERF-02)
 * Cache-first for fonts + tokens; network-first for state JSON.
 */

const CACHE_NAME = "kaduveti-v1";

const PRECACHE = [
  "/assets/css/tokens.css",
  "/assets/fonts/IBMPlexSans-Regular.woff2",
  "/assets/fonts/NotoSansTamil-Regular.woff2",
  "/outputs/dashboard_v3.html",
];

self.addEventListener("install", (event) => {
  event.waitUntil(
    caches.open(CACHE_NAME).then((cache) => cache.addAll(PRECACHE))
  );
  self.skipWaiting();
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches.keys().then((keys) =>
      Promise.all(keys.filter((k) => k !== CACHE_NAME).map((k) => caches.delete(k)))
    )
  );
  self.clients.claim();
});

self.addEventListener("fetch", (event) => {
  const url = new URL(event.request.url);

  // Network-first for state JSON (fresh data matters)
  if (url.pathname.endsWith(".json")) {
    event.respondWith(
      fetch(event.request)
        .catch(() => caches.match(event.request))
    );
    return;
  }

  // Cache-first for static assets
  event.respondWith(
    caches.match(event.request).then(
      (cached) => cached || fetch(event.request).then((res) => {
        if (res.ok) {
          caches.open(CACHE_NAME).then((c) => c.put(event.request, res.clone()));
        }
        return res;
      })
    )
  );
});
