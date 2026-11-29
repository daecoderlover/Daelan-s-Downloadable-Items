// Shared Offline Storage Helper (Connects script.js & download.html)
window.DaelanOfflineStorage = {
    CACHE_NAME: "daelan-offline-locals-v1",

    toDirectUrl(url) {
        if (!url) return "";
        return url
            .replace("https://github.com", "https://githubusercontent.com")
            .replace("/raw/refs/heads/", "/")
            .replace("/blob/refs/heads/", "/")
            .replace("/blob/", "/")
            .replace("/raw/", "/");
    },

    async saveItemInBackground(item) {
        if (!item || !Array.isArray(item.downloadLinks)) return false;
        const cache = await caches.open(this.CACHE_NAME);
        for (const link of item.downloadLinks) {
            const directUrl = this.toDirectUrl(link.url);
            const res = await fetch(directUrl);
            if (!res.ok) throw new Error("Failed to fetch " + link.name);
            await cache.put(directUrl, res.clone());
        }
        return true;
    },

    async removeItemFromBackground(item) {
        if (!item || !Array.isArray(item.downloadLinks)) return;
        const cache = await caches.open(this.CACHE_NAME);
        for (const link of item.downloadLinks) {
            await cache.delete(this.toDirectUrl(link.url), { ignoreSearch: true });
            await cache.delete(link.url, { ignoreSearch: true });
        }
    },

    async getSavedBlob(link) {
        if (!link) return null;
        const cache = await caches.open(this.CACHE_NAME);
        const directUrl = this.toDirectUrl(link.url);
        const match =
            (await cache.match(directUrl, { ignoreSearch: true })) ||
            (await cache.match(link.url, { ignoreSearch: true }));
        return match ? await match.blob() : null;
    }
};

window.handleDownload = function(itemId) {
    const item = items.find(i => i.id === itemId);
    if (!item) return;

    const isLocal = getSavedLocals().includes(item.id);
    if (!isLocal && !navigator.onLine) {
        alert("Offline Error: This item has a Server tag and requires Wi-Fi or Data. Tap + Add to Locals while online to download it offline!");
        return;
    }

    const history = getDownloadHistory();
    history.unshift({
        id: item.id,
        title: item.title,
        source: isLocal ? "Local" : "Server",
        time: new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })
    });
    localStorage.setItem("daelan-download-history", JSON.stringify(history.slice(0, 30)));

    window.location.href = `download.html?id=${item.id}`;
};

// Failsafe: never allow Cordova splash loader to stay stuck past 2.5s
setTimeout(() => {
    document.querySelectorAll('#app-loader, .loader-overlay, [id*="loader"]').forEach(el => {
        el.style.opacity = '0';
        el.style.pointerEvents = 'none';
        setTimeout(() => el.style.display = 'none', 300);
    });
}, 2500);

// Dismiss Cordova native SplashScreen immediately when page loads
document.addEventListener("deviceready", () => {
    if (navigator.splashscreen && navigator.splashscreen.hide) {
        navigator.splashscreen.hide();
    }
}, false);

setTimeout(() => {
    if (navigator.splashscreen && navigator.splashscreen.hide) {
        navigator.splashscreen.hide();
    }
}, 2000);
