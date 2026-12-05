#!/usr/bin/env python3
import sys
import os
import re
import json
import base64
import subprocess
import urllib.request

REPO_DIR = os.path.dirname(os.path.realpath(__file__))
DOWNLOAD_DIR = "/sdcard/Download"
WORKER_URL = "https://daecoderlover-upload.daecoderlover.workers.dev"
GITHUB_RAW = "https://" + "raw.githubusercontent" + ".com/daecoderlover/Daelan-s-Downloadable-Items/main/"
PWA_URL = "https://daecoderlover.github.io/Daelan-s-Downloadable-Items/"

def fetch(url, method="GET", body=None, headers=None, save_to=None):
    req = urllib.request.Request(
        url,
        data=body,
        headers=headers or {"User-Agent": "dae-cli/1.5"},
        method=method
    )
    with urllib.request.urlopen(req, timeout=60) as resp:
        data = resp.read()
        if save_to:
            os.makedirs(os.path.dirname(save_to), exist_ok=True)
            with open(save_to, "wb") as f:
                f.write(data)
            return save_to
        return data.decode("utf-8")

def load_items():
    # 1. Future download.json support (local repo first, then live GitHub fetch)
    json_path = os.path.join(REPO_DIR, "download.json")
    if os.path.exists(json_path):
        with open(json_path, "r", encoding="utf-8") as f:
            return json.load(f)
    try:
        return json.loads(fetch(GITHUB_RAW + "download.json"))
    except Exception:
        pass

    # 2. Parse const items from script.js today (local repo first, then live GitHub fetch)
    local_js = os.path.join(REPO_DIR, "script.js")
    if os.path.exists(local_js):
        with open(local_js, "r", encoding="utf-8") as f:
            js_text = f.read()
    else:
        js_text = fetch(GITHUB_RAW + "script.js")

    items = []
    # Matches downloadLinks: [ ... ] (and fallback links: [ ... ])
    blocks = re.findall(r'\bid\s*:\s*(\d+).*?(?:downloadLinks|links)\s*:\s*\[(.*?)\]', js_text, re.DOTALL)
    for item_id, links_block in blocks:
        pos = js_text.find(f"id: {item_id}")
        title_m = re.search(r'title\s*:\s*["\']([^"\']+)["\']', js_text[pos:pos + 400])
        url_m = re.search(r'url\s*:\s*["\']([^"\']+)["\']', links_block)
        name_m = re.search(r'name\s*:\s*["\']([^"\']+)["\']', links_block)
        if url_m:
            raw_url = url_m.group(1)
            # Resolve relative paths like "assets/sample-1.jpg" to your repo's raw URL
            if not raw_url.startswith("http"):
                raw_url = GITHUB_RAW + raw_url.lstrip("./")
            items.append({
                "id": int(item_id),
                "title": title_m.group(1) if title_m else f"Item #{item_id}",
                "file": name_m.group(1) if name_m else os.path.basename(raw_url.split("?")[0]),
                "url": raw_url
            })
    return items               

def cmd_upload(rel_path):
    full_path = os.path.abspath(rel_path)
    if not os.path.isfile(full_path):
        print(f"[Error] File not found: {full_path}")
        sys.exit(1)

    size_mb = os.path.getsize(full_path) / (1024 * 1024)
    if size_mb > 100:
        print(f"[Error] File is {size_mb:.2f} MB (exceeds 100 MB limit).")
        sys.exit(1)

    file_name = os.path.basename(full_path)
    print(f"Fetching upload relay for {file_name} ({size_mb:.2f} MB) -> files_for_download/assets/ ...")
    with open(full_path, "rb") as f:
        b64 = base64.b64encode(f.read()).decode("utf-8")

    payload = json.dumps({"fileName": file_name, "base64Content": b64}).encode("utf-8")
    try:
        raw_res = fetch(
            WORKER_URL,
            method="POST",
            body=payload,
            headers={"Content-Type": "application/json", "User-Agent": "dae-cli/1.5"}
        )
        res = json.loads(raw_res)
        print(f"[Success] Uploaded {res.get('file', file_name)} to files_for_download!")
    except Exception as e:
        print(f"[Failed] {e}")
        sys.exit(1)

def cmd_download(item_id_str):
    try:
        target_id = int(item_id_str)
    except ValueError:
        print("[Error] ID must be an integer (example: dae download 2)")
        sys.exit(1)

    items = load_items()
    match = next((it for it in items if it["id"] == target_id), None)
    if not match:
        avail = ", ".join(str(it["id"]) for it in items) or "none"
        print(f"[Error] Item #{target_id} not found. Available IDs: {avail}")
        sys.exit(1)

    fname = match["file"] or f"daelan_item_{target_id}"
    dest = os.path.join(DOWNLOAD_DIR, fname)
    print(f"Fetching #{target_id}: {match['title']} -> {dest}")
    fetch(match["url"], save_to=dest)
    print(f"[Saved] {dest}")

def cmd_install(pkg_type):
    pkg = pkg_type.lower().strip()

    if pkg in ("web_pwa", "pwa"):
        print(f"Opening PWA download link: {PWA_URL}")
        subprocess.run(["termux-open-url", PWA_URL], check=False)
        return

    package_files = {
        "apk": "DaelansDownloads.apk",
        "exe": "DaelansDownloads.exe",
        "msi": "DaelansDownloads.msi",
        "ipk": "DaelansDownloads.ipk"
    }

    if pkg not in package_files:
        print("[Error] Invalid package choice. Use: apk, web_pwa (or pwa), exe, ipk, msi")
        sys.exit(1)

    target_file = package_files[pkg]
    dest = os.path.join(DOWNLOAD_DIR, target_file)
    print(f"Fetching {target_file} -> {dest} ...")
    try:
        fetch(GITHUB_RAW + target_file, save_to=dest)
        print(f"[Saved] {dest}")
        if pkg == "apk":
            print("[Launching] Opening Android Package Installer...")
            subprocess.run(["termux-open", dest], check=False)
    except Exception as e:
        print(f"[Not Available Yet] Could not fetch {target_file}: {e}")

def main():
    if len(sys.argv) < 3:
        print("Usage:")
        print("  dae upload <file_path>")
        print("  dae download <id>")
        print("  dae install <apk|web_pwa|pwa|exe|ipk|msi>")
        sys.exit(1)

    action = sys.argv[1].lower()
    arg = sys.argv[2]

    if action == "upload":
        cmd_upload(arg)
    elif action == "download":
        cmd_download(arg)
    elif action == "install":
        cmd_install(arg)
    else:
        print(f"[Error] Unknown command '{action}'. Use upload, download, or install.")
        sys.exit(1)

if __name__ == "__main__":
    main()
  
