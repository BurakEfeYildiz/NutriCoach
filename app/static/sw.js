/* NutriCoach service worker: fast repeat loads and an offline fallback.
   Static assets are cache-first (their URLs carry ?v=N); pages are network-first;
   API calls are never cached so data always comes from the server. */
const VERSION = "nc-v12";
const SHELL = [
  "/static/css/app.css?v=12",
  "/static/assets/icons.svg?v=12",
  "/static/brand/logo-mark.svg",
  "/static/brand/mascot-thinking.svg",
  "/static/js/api.js?v=12",
  "/static/js/ui.js?v=12",
  "/static/js/food-sheet.js?v=12",
  "/static/js/theme-init.js",
];

self.addEventListener("install", (event) => {
  event.waitUntil(caches.open(VERSION).then((cache) => cache.addAll(SHELL)).then(() => self.skipWaiting()));
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches.keys()
      .then((keys) => Promise.all(keys.filter((key) => key !== VERSION).map((key) => caches.delete(key))))
      .then(() => self.clients.claim()),
  );
});

self.addEventListener("fetch", (event) => {
  const request = event.request;
  if (request.method !== "GET") return;
  const url = new URL(request.url);
  if (url.origin !== self.location.origin || url.pathname.startsWith("/api/")) return;

  if (url.pathname.startsWith("/static/")) {
    event.respondWith(
      caches.match(request).then((hit) => hit || fetch(request).then((response) => {
        if (response.ok) caches.open(VERSION).then((cache) => cache.put(request, response.clone()));
        return response;
      })),
    );
    return;
  }

  if (request.mode === "navigate") {
    event.respondWith(
      fetch(request)
        .then((response) => {
          if (response.ok && !response.redirected) caches.open(VERSION).then((cache) => cache.put(request, response.clone()));
          return response;
        })
        .catch(() => caches.match(request).then((hit) => hit || new Response(
          '<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>NutriCoach</title><body style="font-family:system-ui;background:#FAF8FC;color:#1F1B2E;display:grid;place-items:center;min-height:100vh;margin:0;text-align:center;padding:24px"><div><h1 style="font-size:20px">Bağlantı yok</h1><p>İnternete bağlanınca NutriCoach kaldığın yerden devam eder.</p></div>',
          { headers: { "Content-Type": "text/html; charset=utf-8" } },
        ))),
    );
  }
});
