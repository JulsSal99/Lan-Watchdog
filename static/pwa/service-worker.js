const scopeId = new URL(self.registration.scope).pathname
  .replace(/^\/+|\/+$/g, "")
  .replace(/[^a-z0-9]+/gi, "-") || "root";
const CACHE_PREFIX = `lan-watchdog-pwa-${scopeId}-`;
const CACHE_NAME = `${CACHE_PREFIX}v1`;

self.addEventListener("install", (event) => {
  event.waitUntil((async () => {
    const appScope = self.registration.scope;
    const buildManifestUrl = new URL("static/react/manifest.json", appScope);
    const pwaManifestUrl = new URL("manifest.webmanifest", appScope);
    const [buildResponse, pwaResponse] = await Promise.all([
      fetch(buildManifestUrl),
      fetch(pwaManifestUrl)
    ]);

    if (!buildResponse.ok || !pwaResponse.ok) {
      throw new Error("Unable to load LAN Watchdog's install assets.");
    }

    const buildManifest = await buildResponse.json();
    const pwaManifest = await pwaResponse.json();
    const entry = buildManifest["index.html"];
    if (!entry?.file) {
      throw new Error("The frontend build manifest has no entry file.");
    }

    const assetRoot = new URL("static/react/", appScope);
    const assets = [
      appScope,
      pwaManifestUrl.href,
      new URL(entry.file, assetRoot).href,
      ...(entry.css || []).map((asset) => new URL(asset, assetRoot).href),
      ...(pwaManifest.icons || []).map((icon) => new URL(icon.src, appScope).href),
      ...[
        "static/favicon.svg",
        "static/icons/access-point.svg",
        "static/icons/cellulare.svg",
        "static/icons/generico.svg",
        "static/icons/laptop.svg",
        "static/icons/pc-fisso.svg",
        "static/icons/pc.svg",
        "static/icons/router.svg",
        "static/icons/server.svg"
      ].map((asset) => new URL(asset, appScope).href)
    ];

    const cache = await caches.open(CACHE_NAME);
    await cache.addAll([...new Set(assets)]);
    await self.skipWaiting();
  })());
});

self.addEventListener("activate", (event) => {
  event.waitUntil((async () => {
    const cacheNames = await caches.keys();
    await Promise.all(
      cacheNames
        .filter((name) => name.startsWith(CACHE_PREFIX) && name !== CACHE_NAME)
        .map((name) => caches.delete(name))
    );
    await self.clients.claim();
  })());
});

self.addEventListener("fetch", (event) => {
  const request = event.request;
  const requestUrl = new URL(request.url);
  if (
    request.method !== "GET" ||
    requestUrl.origin !== self.location.origin ||
    requestUrl.pathname.includes("/api/")
  ) {
    return;
  }

  event.respondWith((async () => {
    const cache = await caches.open(CACHE_NAME);
    if (request.mode === "navigate") {
      try {
        const response = await fetch(request);
        if (response.ok) await cache.put(request, response.clone());
        return response;
      } catch {
        return (
          await cache.match(request) ||
          await cache.match(self.registration.scope) ||
          Response.error()
        );
      }
    }

    const cached = await cache.match(request);
    if (cached) return cached;

    const response = await fetch(request);
    if (response.ok && response.type === "basic") {
      await cache.put(request, response.clone());
    }
    return response;
  })());
});
