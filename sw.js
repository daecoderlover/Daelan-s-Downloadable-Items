const CACHE_NAME = "v1.5.9.2";
const OFFLINE_CACHE = "daelan-offline-locals-v1";
const ROLLBACK_CACHE = "daelan-beta-rollback-v1";
const ROLLBACK_KEY = new URL("__daelan_beta_rollback__", self.registration.scope).href;
const CORE_ASSETS = [
  "./",
  "./index.html",
  "./style.css",
  "./script.js",
  "./dae.py",
  "./items.json",
  "./loader-hook.js",
  "./download.html",
  "./docs.html",
  "./manifest.json",
  "./download-icon192.png",
  "./download-icon512.png",
  "./Daelan_0_web/assets/cordova.png",
  "./Daelan_0_web/assets/webview.png"
];
const CORE_ASSET_URLS = CORE_ASSETS.map(asset => new URL(asset, self.registration.scope).href);
const IS_BETA = CACHE_NAME.includes("(Beta)");

let selectedRollbackCache = null;
let rollbackSelectionLoaded = false;
let rollbackSelectionPromise = null;

function isVersionCache(name) {
  return /^v\d/i.test(name);
}

async function hasRequiredAppAssets(cacheName) {
  if (!isVersionCache(cacheName)) return false;

  const cache = await caches.open(cacheName);
  const cachedAssets = await Promise.all(
    CORE_ASSET_URLS.map(url => cache.match(url))
  );
  return cachedAssets.every(response => response && response.ok);
}

async function getCompleteVersionCaches(cacheNames) {
  const versions = await Promise.all(
    cacheNames.filter(isVersionCache).map(async name => {
      const isComplete = await hasRequiredAppAssets(name);
      return isComplete ? name : null;
    })
  );
  return versions.filter(Boolean);
}

async function loadRollbackSelection() {
  selectedRollbackCache = null;
  if (!IS_BETA) {
    rollbackSelectionLoaded = true;
    return;
  }

  const rollbackCache = await caches.open(ROLLBACK_CACHE);
  const response = await rollbackCache.match(ROLLBACK_KEY);
  if (!response) {
    rollbackSelectionLoaded = true;
    return;
  }

  const selectedVersion = await response.text();
  const cacheNames = await caches.keys();
  if (
    selectedVersion !== CACHE_NAME &&
    selectedVersion !== OFFLINE_CACHE &&
    selectedVersion !== ROLLBACK_CACHE &&
    isVersionCache(selectedVersion) &&
    cacheNames.includes(selectedVersion) &&
    await hasRequiredAppAssets(selectedVersion)
  ) {
    selectedRollbackCache = selectedVersion;
  }
  rollbackSelectionLoaded = true;
}

function ensureRollbackSelection() {
  if (rollbackSelectionLoaded) return Promise.resolve();
  if (!rollbackSelectionPromise) {
    rollbackSelectionPromise = loadRollbackSelection()
      .finally(() => {
        rollbackSelectionPromise = null;
      });
  }
  return rollbackSelectionPromise;
}

async function getVersionInfo() {
  if (IS_BETA) await ensureRollbackSelection();
  const cacheNames = await caches.keys();
  return {
    type: "VERSION_UPDATE",
    version: CACHE_NAME,
    cachedVersions: IS_BETA
      ? await getCompleteVersionCaches(cacheNames)
      : [],
    selectedVersion: selectedRollbackCache
  };
}

self.addEventListener("install", (event) => {
  event.waitUntil(
    caches.open(CACHE_NAME)
      .then(cache => Promise.allSettled(CORE_ASSET_URLS.map(url => cache.add(url))))
      .then(() => self.skipWaiting())
  );
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    (async () => {
      if (IS_BETA) {
        await ensureRollbackSelection();
      } else {
        const cacheNames = await caches.keys();
        await Promise.all(
          cacheNames
            .filter(name => name !== CACHE_NAME && name !== OFFLINE_CACHE)
            .map(name => caches.delete(name))
        );
      }
    })()
    .then(() => self.clients.claim())
    .then(() => self.clients.matchAll({ type: "window" }))
    .then(clients => {
      return getVersionInfo().then(versionInfo => {
        clients.forEach(client => client.postMessage(versionInfo));
      });
    })
  );
});

self.addEventListener("message", (event) => {
  if (!event.data) return;

  if (event.data.type === "GET_VERSION") {
    event.waitUntil(
      getVersionInfo().then(versionInfo => {
        if (event.source) event.source.postMessage(versionInfo);
      })
    );
  }

  if (event.data.type === "SELECT_ROLLBACK_VERSION" && IS_BETA) {
    event.waitUntil((async () => {
      const selectedVersion = event.data.version;
      const cacheNames = await caches.keys();
      const rollbackCache = await caches.open(ROLLBACK_CACHE);

      if (selectedVersion === CACHE_NAME || selectedVersion === "") {
        await rollbackCache.delete(ROLLBACK_KEY);
        selectedRollbackCache = null;
        rollbackSelectionLoaded = true;
      } else if (
        typeof selectedVersion === "string" &&
        isVersionCache(selectedVersion) &&
        cacheNames.includes(selectedVersion)
      ) {
        if (!(await hasRequiredAppAssets(selectedVersion))) {
          if (event.source) {
            event.source.postMessage({ type: "ROLLBACK_FAILED" });
          }
          return;
        }
        await rollbackCache.put(ROLLBACK_KEY, new Response(selectedVersion));
        selectedRollbackCache = selectedVersion;
        rollbackSelectionLoaded = true;
      } else {
        if (event.source) {
          event.source.postMessage({ type: "ROLLBACK_FAILED" });
        }
        return;
      }

      if (event.source) {
        event.source.postMessage({
          type: "ROLLBACK_UPDATED",
          selectedVersion: selectedRollbackCache
        });
      }
    })().catch(error => {
      console.error("Failed to update beta rollback selection:", error);
      if (event.source) event.source.postMessage({ type: "ROLLBACK_FAILED" });
    }));
  }

  if (event.data.type === "SAVE_LOCAL_ITEM") {
    caches.open(OFFLINE_CACHE).then(async (cache) => {
      for (const url of event.data.urls) {
        const directUrl = url.replace(
          "https://github.com",
          "https://githubusercontent.com"
        );
        try {
          const response = await fetch(directUrl);
          if (response.ok) {
            await cache.put(url, response);
          }
        } catch (e) {
          console.warn("Skipped uncached asset:", directUrl);
        }
      }
    }).then(() => {
      event.source.postMessage({
        type: "LOCAL_ITEM_SAVED",
        id: event.data.id
      });
    }).catch((err) => {
      console.error("Failed to cache item locally:", err);
      event.source.postMessage({
        type: "LOCAL_ITEM_FAILED",
        id: event.data.id
      });
    });
  }

  if (event.data.type === "REMOVE_LOCAL_ITEM") {
    caches.open(OFFLINE_CACHE).then((cache) => {
      return Promise.all(event.data.urls.map(url => cache.delete(url)));
    });
  }
});

self.addEventListener("fetch", (event) => {
  if (event.request.method !== "GET") return;
  event.respondWith((async () => {
    const offlineCache = await caches.open(OFFLINE_CACHE);
    const cachedLocalFile = await offlineCache.match(event.request, { ignoreSearch: true });
    if (cachedLocalFile) return cachedLocalFile;

    if (new URL(event.request.url).origin !== self.location.origin) {
      return fetch(event.request);
    }

    if (IS_BETA) {
      await ensureRollbackSelection();
      if (selectedRollbackCache) {
        const rollbackCache = await caches.open(selectedRollbackCache);
        const rollbackResponse = await rollbackCache.match(event.request, { ignoreSearch: true });
        if (rollbackResponse) return rollbackResponse;

        const currentCache = await caches.open(CACHE_NAME);
        const currentResponse = await currentCache.match(event.request, { ignoreSearch: true });
        if (currentResponse) return currentResponse;
      }
    }

    try {
      return await fetch(event.request);
    } catch (error) {
      const currentCache = await caches.open(CACHE_NAME);
      const currentResponse = await currentCache.match(event.request, { ignoreSearch: true });
      if (currentResponse) return currentResponse;
      throw error;
    }
  })());
});
