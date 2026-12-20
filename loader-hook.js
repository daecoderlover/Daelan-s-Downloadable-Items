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
        if (!item || !Array.isArray(item.downloadLinks)) return false;
        const cache = await caches.open(this.CACHE_NAME);
        for (const link of item.downloadLinks) {
            const directUrl = this.toDirectUrl(link.url);
            const res = await fetch(directUrl);
            if (!res.ok) throw new Error("Failed to fetch " + link.name);
            const cloned = res.clone();
            await cache.put(directUrl, res);
            const blob = await cloned.blob();
            await this.saveToCordovaDataDir(`${item.id}_${link.name}`, blob);
        }
        return true;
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
