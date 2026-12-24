#!/usr/bin/env python3
import sys
import os
import json
import base64
import time
import shutil
import subprocess
import urllib.request
import urllib.error
import struct
import hashlib
import secrets

REPO_DIR = os.path.dirname(os.path.realpath(__file__))
DOWNLOAD_DIR = "/sdcard/Download" if os.path.exists("/sdcard/Download") else os.path.join(os.path.expanduser("~"), "Downloads")
WORKER_URL = "https://daecoderlover-upload.daecoderlover.workers.dev"
GITHUB_RAW = "https://raw.githubusercontent.com/daecoderlover/Daelan-s-Downloadable-Items/main/"
# Catalog metadata lives on main; uploaded binary assets live on the review branch.
GITHUB_ASSET_RAW = "https://raw.githubusercontent.com/daecoderlover/Daelan-s-Downloadable-Items/files_for_download/"
PWA_URL = "https://daecoderlover.github.io/Daelan-s-Downloadable-Items/"
REPO_URL = "https://github.com/daecoderlover/Daelan-s-Downloadable-Items"

if os.name == "nt":
    os.system("")

BLUE = "\033[94m"
GREEN = "\033[92m"
RED = "\033[91m"
RESET = "\033[0m"

def render_blue_bar(label, percent):
    width = 28
    filled = int(width * percent / 100)
    bar = "█" * filled + "░" * (width - filled)
    sys.stdout.write(f"\r{BLUE}[{bar}] {percent:3d}% {label}{RESET}")
    sys.stdout.flush()
    if percent >= 100:
        sys.stdout.write("\n")
        sys.stdout.flush()

def fetch_with_progress(url, save_to=None, label="Downloading"):
    req = urllib.request.Request(url, headers={"User-Agent": "dae-cli/0.0.2"})
    with urllib.request.urlopen(req, timeout=60) as resp:
        total = resp.headers.get("Content-Length")
        total_size = int(total) if total and total.isdigit() else 0
        downloaded = 0
        chunks = []
        if save_to:
            os.makedirs(os.path.dirname(os.path.abspath(save_to)), exist_ok=True)
            f = open(save_to, "wb")
        else:
            f = None
        try:
            while True:
                chunk = resp.read(8192)
                if not chunk:
                    break
                if f:
                    f.write(chunk)
                else:
                    chunks.append(chunk)
                downloaded += len(chunk)
                pct = min(99, int(downloaded * 100 / total_size)) if total_size > 0 else min(95, int((downloaded / 1024) % 95) + 5)
                render_blue_bar(label, pct)
            render_blue_bar(label, 100)
        finally:
            if f:
                f.close()
        return save_to if save_to else b"".join(chunks).decode("utf-8")

def fetch_text(url):
    req = urllib.request.Request(url, headers={"User-Agent": "dae-cli/0.0.2"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        return resp.read().decode("utf-8")

def load_items():
    local_json = os.path.join(REPO_DIR, "items.json")
    if os.path.exists(local_json):
        with open(local_json, "r", encoding="utf-8") as f:
            raw_items = json.load(f)
    else:
        raw_items = json.loads(fetch_text(GITHUB_RAW + "items.json"))
    items = []
    for it in raw_items:
        try:
            if not isinstance(it, dict) or "id" not in it:
                print(f"{RED}[Warning] Skipped malformed catalog entry (missing id){RESET}")
                continue
            links = it.get("downloadLinks") or it.get("links") or []
            if not links:
                continue
            first_link = links[0]
            raw_url = first_link.get("url", "")
            if raw_url and not raw_url.startswith("http"):
                # Uploaded assets are committed to the files_for_download branch
                raw_url = GITHUB_ASSET_RAW + raw_url.lstrip("./")
            items.append({
                "id": int(it["id"]),
                "title": it.get("title", f"Item #{it['id']}"),
                "file": first_link.get("name") or os.path.basename(raw_url.split("?")[0]),
                "url": raw_url
            })
        except (KeyError, ValueError, TypeError) as e:
            print(f"{RED}[Warning] Skipped catalog entry: {e}{RESET}")
            continue
    return items

def cmd_upload(rel_path):
    full_path = os.path.abspath(rel_path)
    if not os.path.isfile(full_path):
        print(f"{RED}[Error] File not found: {full_path}{RESET}")
        return
    size_mb = os.path.getsize(full_path) / (1024 * 1024)
    if size_mb > 100:
        print(f"{RED}[Error] File is {size_mb:.2f} MB (exceeds 100 MB limit).{RESET}")
        return
    file_name = os.path.basename(full_path)
    print(f"{GREEN}[Success] Uploading {file_name} ({size_mb:.2f} MB) -> files_for_download/assets/{RESET}")
    render_blue_bar(f"Encoding {file_name}", 25)
    with open(full_path, "rb") as f:
        b64 = base64.b64encode(f.read()).decode("utf-8")
    render_blue_bar(f"Sending {file_name}", 65)
    payload = json.dumps({"fileName": file_name, "base64Content": b64}).encode("utf-8")
    req = urllib.request.Request(WORKER_URL, data=payload, headers={"Content-Type": "application/json", "User-Agent": "dae-cli/0.0.2"}, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=180) as resp:
            res = json.loads(resp.read().decode("utf-8"))
            render_blue_bar(f"Uploaded {res.get('file', file_name)}", 100)
            log_upload(file_name, size_mb)
    except Exception as e:
        print(f"\n{RED}[Failed] {e}{RESET}")

def cmd_download(item_id_str):
    try:
        target_id = int(item_id_str)
    except ValueError:
        print(f"{RED}[Error] ID must be an integer (example: download 1){RESET}")
        return
    try:
        items = load_items()
    except Exception as e:
        print(f"{RED}[Error] Could not load items.json: {e}{RESET}")
        return
    match = next((it for it in items if it["id"] == target_id), None)
    if not match:
        avail = ", ".join(str(it["id"]) for it in items) or "none"
        print(f"{RED}[Error] Item #{target_id} not found. Available IDs: {avail}{RESET}")
        return
    fname = match["file"] or f"daelan_item_{target_id}"
    dest = os.path.join(DOWNLOAD_DIR, fname)
    print(f"{GREEN}[Success] Downloading #{target_id}: {match['title']} -> {dest}{RESET}")
    try:
        fetch_with_progress(match["url"], save_to=dest, label=fname)
        log_download(target_id, match["title"])
    except Exception as e:
        # Remove a partial/corrupt download instead of leaving it on disk
        try:
            if os.path.exists(dest):
                os.remove(dest)
        except OSError:
            pass
        print(f"\n{RED}[Failed] {e}{RESET}")

def cmd_config():
    print("""============================================================
DAE CONFIG
============================================================
CLI Version: 0.0.2
Items JSON Source: Local (if present) or GitHub Raw
Download Directory: """ + DOWNLOAD_DIR + """
Worker URL: """ + WORKER_URL + """
GitHub Raw: """ + GITHUB_RAW + """
PWA URL: """ + PWA_URL + """
============================================================""")

def cmd_config_download():
    home = os.path.expanduser("~")
    dest = os.path.join(home, "keystore.txt")
    if os.path.exists(dest):
        print(f"{RED}[Notice] keystore.txt already exists at {dest}!{RESET}")
        return
    content = """# Daelan's Downloadable Items — Local Keystore
# LOCAL ONLY — NEVER upload this file to GitHub or share it publicly!
password=
atlas=
key=
"""
    with open(dest, "w", encoding="utf-8") as f:
        f.write(content)
    print(f"{GREEN}[Success] Created new local keystore.txt -> {dest}{RESET}")

def cmd_docs():
    print("""============================================================
DAELAN'S DOWNLOADABLE ITEMS DOCS (v1.5.0.15 / CLI v0.0.2)
============================================================
GitHub Repository: https://github.com/daecoderlover/Daelan-s-Downloadable-Items
Live Storefront:   https://daecoderlover.github.io/Daelan-s-Downloadable-Items/
[HOW TO USE]
- download <id>                  Download item from items.json to device Downloads
- upload <file_path>             Upload file (max 100 MB) to files_for_download
- config                         Print current configuration
- config download                Create local keystore.txt
- user create                    Create new local user profile
- user show                      Show your username & download/upload history
- install <apk|pwa|exe|ipk|msi>  Install app package to your device
- pkg update dae                 Sync latest dae.py & items.json from GitHub
- docs                           Print this documentation in terminal
- exit                           Exit D: prompt
[BUG FIXES & CHANGELOG]
* v1.5.0.15: Moved item catalog to items.json with offline Service Worker caching.
* v0.0.2 CLI: Added interactive D: shell for Termux, CMD, PowerShell, and macOS.
* Fix: Validated items.json key quoting & stripped Windows CRLF for Termux.
* Fix: Added safety filter blocking unverified executable uploads on web.
[Q&A]
Q: Where do downloads go?
A: /sdcard/Download on Android Termux, or your ~/Downloads folder on PC/Mac.
Q: Why isn't my upload live right away?
A: Uploads go to the files_for_download branch for review before items.json.
============================================================""")

def get_user_folder():
    home = os.path.expanduser("~")
    return os.path.join(home, ".daelan")

PBKDF2_ITERATIONS = 120_000

def _hash_password(password: str, salt_hex: str) -> str:
    return hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"), bytes.fromhex(salt_hex), PBKDF2_ITERATIONS
    ).hex()

def cmd_user_create():
    folder = get_user_folder()
    os.makedirs(folder, exist_ok=True)
    bin_path = os.path.join(folder, "user.bin")
    json_path = os.path.join(folder, "user.json")
    if os.path.exists(bin_path):
        print(f"{RED}[Notice] User already exists!{RESET}")
        return
    username = input("Username: ")
    print(f"{RED}WARNING: Password will be VISIBLE as you type!{RESET}")
    password = input("Password: ")
    salt_hex = secrets.token_hex(16)
    pw_hash = _hash_password(password, salt_hex)
    with open(bin_path, "wb") as f:
        un_bytes = username.encode("utf-8")
        salt_bytes = salt_hex.encode("utf-8")
        hash_bytes = pw_hash.encode("utf-8")
        f.write(struct.pack("I", len(un_bytes)))
        f.write(un_bytes)
        f.write(struct.pack("I", len(salt_bytes)))
        f.write(salt_bytes)
        f.write(struct.pack("I", len(hash_bytes)))
        f.write(hash_bytes)
    initial_history = {"downloads": [], "uploads": []}
    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(initial_history, f, indent=2)
    print(f"{GREEN}[Success] New user created! (password stored as PBKDF2-SHA256 hash){RESET}")

def read_user_bin():
    """Returns (username, salt_hex, pw_hash_hex) or (None, None, None)."""
    bin_path = os.path.join(get_user_folder(), "user.bin")
    if not os.path.exists(bin_path):
        return None, None, None
    try:
        with open(bin_path, "rb") as f:
            un_len = struct.unpack("I", f.read(4))[0]
            username = f.read(un_len).decode("utf-8")
            salt_len = struct.unpack("I", f.read(4))[0]
            salt_hex = f.read(salt_len).decode("utf-8")
            hash_len = struct.unpack("I", f.read(4))[0]
            pw_hash = f.read(hash_len).decode("utf-8")
        return username, salt_hex, pw_hash
    except (struct.error, UnicodeDecodeError, OSError) as e:
        print(f"{RED}[Warning] user.bin unreadable: {e}{RESET}")
        return None, None, None

def cmd_user_login():
    username = input("Username: ")
    password = input("Password: ")
    stored_user, salt_hex, pw_hash = read_user_bin()
    if not stored_user:
        print(f"{RED}[Notice] No user found! Run 'user create' first!{RESET}")
        return
    if username != stored_user or not secrets.compare_digest(_hash_password(password, salt_hex), pw_hash):
        print(f"{RED}[Error] Invalid username or password.{RESET}")
        return
    print(f"{GREEN}[Success] Welcome back, {stored_user}!{RESET}")

def read_user_history():
    json_path = os.path.join(get_user_folder(), "user.json")
    if not os.path.exists(json_path):
        return None
    with open(json_path, "r", encoding="utf-8") as f:
        return json.load(f)

def log_download(item_id, title):
    json_path = os.path.join(get_user_folder(), "user.json")
    if not os.path.exists(json_path):
        return
    with open(json_path, "r", encoding="utf-8") as f:
        history = json.load(f)
    history["downloads"].append({"item_id": item_id, "title": title, "timestamp": time.strftime("%Y-%m-%d %H:%M:%S")})
    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(history, f, indent=2)

def log_upload(filename, size_mb):
    json_path = os.path.join(get_user_folder(), "user.json")
    if not os.path.exists(json_path):
        return
    with open(json_path, "r", encoding="utf-8") as f:
        history = json.load(f)
    history["uploads"].append({"filename": filename, "size_mb": round(size_mb, 2), "timestamp": time.strftime("%Y-%m-%d %H:%M:%S")})
    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(history, f, indent=2)

def cmd_user_show():
    username, _, _ = read_user_bin()
    history = read_user_history()
    if not username or not history:
        print(f"{RED}[Notice] No user found! Run 'user create' first!{RESET}")
        return
    print(f"{BLUE}Username: {username}{RESET}")
    print(f"{BLUE}Download History:{RESET}")
    for entry in history["downloads"]:
        print(f"- [{entry['timestamp']}] #{entry['item_id']} {entry['title']}")
    print(f"{BLUE}Upload History:{RESET}")
    for entry in history["uploads"]:
        print(f"- [{entry['timestamp']}] {entry['filename']} ({entry['size_mb']} MB)")

INSTALLERS = {
    "apk": ("DaelansDownloads.apk", GITHUB_RAW + "DaelansDownloads.apk"),
    "exe": ("DaelansDownloads.exe", GITHUB_RAW + "DaelansDownloads.exe"),
    "deb": ("daelan-cli_0.0.2_all.deb", GITHUB_RAW + "daelan-cli_0.0.2_all.deb"),
}

def cmd_install(kind: str):
    kind = (kind or "").lower()
    if kind not in INSTALLERS:
        print(f"{YELLOW}Supported installers: {', '.join(INSTALLERS)}. PWA/ipk/msi are not published yet.{RESET}")
        return
    name, url = INSTALLERS[kind]
    dest = os.path.join(DOWNLOAD_DIR, name)
    os.makedirs(DOWNLOAD_DIR, exist_ok=True)
    print(f"{GREEN}Fetching {name}...{RESET}")
    fetch_with_progress(url, save_to=dest, label=name)
    print(f"{GREEN}[Success] Installer saved to {dest}{RESET}")
    try:
        if os.name == "nt":
            os.startfile(dest)
        elif sys.platform == "darwin":
            subprocess.Popen(["open", dest])
        else:
            subprocess.Popen(["xdg-open", dest])
    except Exception:
        pass

def cmd_pkg_update():
    """Refresh CLI and catalog locally; works without a git clone."""
    updated = []
    for fname, url in [("dae.py", GITHUB_RAW + "dae.py"), ("items.json", GITHUB_RAW + "items.json")]:
        try:
            data = fetch_text(url)
            with open(os.path.join(REPO_DIR, fname), "w", encoding="utf-8") as f:
                f.write(data)
            updated.append(fname)
        except Exception as e:
            print(f"{RED}[Failed] {fname}: {e}{RESET}")
    if updated:
        print(f"{GREEN}[Success] Updated: {', '.join(updated)}{RESET}")

def run_line(tokens):
    if not tokens:
        return True
    if tokens[0].lower() == "dae":
        tokens = tokens[1:]
    if not tokens:
        return True
    cmd = tokens[0].lower()
    if cmd in ("exit", "quit"):
        return False
    elif cmd == "upload" and len(tokens) >= 2:
        cmd_upload(" ".join(tokens[1:]))
    elif cmd == "download" and len(tokens) >= 2:
        cmd_download(tokens[1])
    elif cmd == "install" and len(tokens) >= 2:
        cmd_install(tokens[1])
    elif cmd == "config":
        if len(tokens) >= 2 and tokens[1].lower() == "download":
            cmd_config_download()
        else:
            cmd_config()
    elif cmd == "user":
        if len(tokens) >= 2 and tokens[1].lower() == "create":
            cmd_user_create()
        elif len(tokens) >= 2 and tokens[1].lower() == "login":
            cmd_user_login()
        elif len(tokens) >= 2 and tokens[1].lower() == "show":
            cmd_user_show()
    elif cmd == "pkg" and len(tokens) >= 3 and tokens[1].lower() in ("install", "update") and tokens[2].lower() == "dae":
        cmd_pkg_update()
    elif cmd == "docs":
        cmd_docs()
    else:
        print("Commands: upload <path> | download <id> | install <apk|exe|deb> | config | config download | user create | user login | user show | pkg update dae | docs | exit")
    return True

def main():
    if len(sys.argv) > 1:
        run_line(sys.argv[1:])
        return
    if os.path.isdir(REPO_DIR):
        os.chdir(REPO_DIR)
    print("Daelan's Downloadable Items Beta v0.0.2 (Using items.json v1.5.0.15 (Beta))")
    while True:
        try:
            raw = input("D: ").strip()
        except (EOFError, KeyboardInterrupt):
            break
        if not run_line(raw.split()):
            break

if __name__ == "__main__":
    main()
