const CACHE_NAME = "scholarium-shell-v22";
const SHELL_ASSETS = [
  "/",
  "/study.html",
  "/vault.html",
  "/auth.html",
  "/styles/tokens.css",
  "/styles/layout.css",
  "/styles/components.css?v=20",
  "/styles/animations.css",
  "/styles/print.css",
  "/scripts/config.js",
  "/scripts/theme.js",
  "/scripts/api-client.js"
];

self.addEventListener("install", (event) => {
  event.waitUntil(
    caches.open(CACHE_NAME).then((cache) => cache.addAll(SHELL_ASSETS)).catch(() => {})
  );
  self.skipWaiting();
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches.keys().then((keys) =>
      Promise.all(keys.filter((k) => k !== CACHE_NAME).map((k) => caches.delete(k)))
    ).then(() => self.clients.claim())
  );
});

self.addEventListener("fetch", (event) => {
  if (event.request.method !== "GET" || event.request.url.includes("/api/")) {
    return;
  }
  event.respondWith(
    fetch(event.request, { cache: "no-cache" })
      .then((resp) => {
        const clone = resp.clone();
        caches.open(CACHE_NAME).then((cache) => cache.put(event.request, clone)).catch(() => {});
        return resp;
      })
      .catch(() => caches.match(event.request))
  );
});
