import os
import json
import struct
import getpass
import time

# Get the hidden .daelan directory
def get_user_folder():
    home = os.path.expanduser("~")
    return os.path.join(home, ".daelan")

# Create new user (user.bin + user.json)
def cmd_user_create():
    folder = get_user_folder()
    os.makedirs(folder, exist_ok=True)
    
    bin_path = os.path.join(folder, "user.bin")
    json_path = os.path.join(folder, "user.json")
    
    if os.path.exists(bin_path):
        print(f"{RED}[Notice] User already exists!{RESET}")
        return
    
    username = input("Username: ")
    password = getpass.getpass("Password: ")
    
    # Write user.bin (binary identity)
    with open(bin_path, "wb") as f:
        un_bytes = username.encode("utf-8")
        pw_bytes = password.encode("utf-8")
        f.write(struct.pack("I", len(un_bytes)))
        f.write(un_bytes)
        f.write(struct.pack("I", len(pw_bytes)))
        f.write(pw_bytes)
    
    # Write user.json (empty history)
    initial_history = {
        "downloads": [],
        "uploads": []
    }
    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(initial_history, f, indent=2)
    
    print(f"{GREEN}[Success] New user created!{RESET}")

# Read user.bin
def read_user_bin():
    bin_path = os.path.join(get_user_folder(), "user.bin")
    if not os.path.exists(bin_path):
        return None, None
    with open(bin_path, "rb") as f:
        un_len = struct.unpack("I", f.read(4))[0]
        username = f.read(un_len).decode("utf-8")
        pw_len = struct.unpack("I", f.read(4))[0]
        password = f.read(pw_len).decode("utf-8")
    return username, password

# Read user.json history
def read_user_history():
    json_path = os.path.join(get_user_folder(), "user.json")
    if not os.path.exists(json_path):
        return None
    with open(json_path, "r", encoding="utf-8") as f:
        return json.load(f)

# Save new download entry to user.json
def log_download(item_id, title):
    json_path = os.path.join(get_user_folder(), "user.json")
    if not os.path.exists(json_path):
        return
    with open(json_path, "r", encoding="utf-8") as f:
        history = json.load(f)
    history["downloads"].append({
        "item_id": item_id,
        "title": title,
        "timestamp": time.strftime("%Y-%m-%d %H:%M:%S")
    })
    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(history, f, indent=2)

# Save new upload entry to user.json
def log_upload(filename, size_mb):
    json_path = os.path.join(get_user_folder(), "user.json")
    if not os.path.exists(json_path):
        return
    with open(json_path, "r", encoding="utf-8") as f:
        history = json.load(f)
    history["uploads"].append({
        "filename": filename,
        "size_mb": round(size_mb, 2),
        "timestamp": time.strftime("%Y-%m-%d %H:%M:%S")
    })
    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(history, f, indent=2)

# Show user profile and history
def cmd_user_show():
    username, _ = read_user_bin()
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
