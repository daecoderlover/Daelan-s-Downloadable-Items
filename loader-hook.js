// Shared Offline Storage Helper (Hidden Data Folder + Browser Cache)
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

    async saveToCordovaDataDir(filename, blob) {
        if (!window.cordova || !window.resolveLocalFileSystemURL || !cordova.file?.dataDirectory) return false;
        return new Promise((resolve) => {
            window.resolveLocalFileSystemURL(cordova.file.dataDirectory, (rootDir) => {
                rootDir.getDirectory(".daelan_offline_locals", { create: true }, (hiddenDir) => {
                    hiddenDir.getFile(filename, { create: true }, (fileEntry) => {
                        fileEntry.createWriter((writer) => {
                            writer.onwriteend = () => resolve(true);
                            writer.onerror = () => resolve(false);
                            writer.write(blob);
                        }, () => resolve(false));
                    }, () => resolve(false));
                }, () => resolve(false));
            }, () => resolve(false));
        });
    },

    async exportFromCordovaDataDir(hiddenFilename, outputFilename) {
        if (!window.cordova || !window.resolveLocalFileSystemURL || !cordova.file?.dataDirectory) return false;
        const hiddenPath = `${cordova.file.dataDirectory}.daelan_offline_locals/${hiddenFilename}`;
        const targetFolder = cordova.file.externalRootDirectory
            ? `${cordova.file.externalRootDirectory}Download/`
            : cordova.file.externalDataDirectory;

        return new Promise((resolve) => {
            window.resolveLocalFileSystemURL(hiddenPath, (srcEntry) => {
                window.resolveLocalFileSystemURL(targetFolder, (destDir) => {
                    srcEntry.copyTo(
                        destDir,
                        outputFilename,
                        () => resolve(true),
                        () => resolve(false)
                    );
                }, () => resolve(false));
            }, () => resolve(false));
        });
    },

    async saveItemInBackground(item) {
        if (!item || !Array.isArray(item.downloadLinks) || !item.downloadLinks.length) return false;
        const cache = await caches.open(this.CACHE_NAME);
        let savedAny = false;
        for (const link of item.downloadLinks) {
            if (!link || !link.url) continue;
            const directUrl = this.toDirectUrl(link.url);
            try {
                const res = await fetch(directUrl, { cache: "no-store" });
                if (!res.ok) throw new Error("Failed to fetch " + link.name + " (HTTP " + res.status + ")");
                // Keep two clones: one for the Cache API, one for the Cordova Data folder blob
                const blobClone = res.clone();
                const keyClone = res.clone();
                await cache.put(directUrl, res);
                // Store under both keys so getSavedBlob() and callers using the original URL agree
                await cache.put(link.url, keyClone);
                const blob = await blobClone.blob();
                await this.saveToCordovaDataDir(`${item.id}_${link.name}`, blob);
                savedAny = true;
            } catch (e) {
                console.warn("Offline save failed for", link.name, e);
            }
        }
        // Only true when at least one real file byte was cached/saved
        return savedAny;
    },

    async removeItemFromBackground(item) {
        if (!item || !Array.isArray(item.downloadLinks)) return;
        const cache = await caches.open(this.CACHE_NAME);
        for (const link of item.downloadLinks) {
            await cache.delete(this.toDirectUrl(link.url), { ignoreSearch: true });
            await cache.delete(link.url, { ignoreSearch: true });
            if (window.cordova && window.resolveLocalFileSystemURL && cordova.file?.dataDirectory) {
                window.resolveLocalFileSystemURL(
                    `${cordova.file.dataDirectory}.daelan_offline_locals/${item.id}_${link.name}`,
                    (fe) => fe.remove(() => {}, () => {}),
                    () => {}
                );
            }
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

// Failsafe: never allow Cordova splash loader to stay stuck past 2.5s
setTimeout(() => {
    document.querySelectorAll('#app-loader, .loader-overlay, [id*="loader"]').forEach(el => {
        el.style.opacity = '0';
        el.style.pointerEvents = 'none';
        setTimeout(() => el.style.display = 'none', 300);
    });
}, 2500);

document.addEventListener("deviceready", () => {
    if (navigator.splashscreen && navigator.splashscreen.hide) {
        navigator.splashscreen.hide();
    }
}, false);
