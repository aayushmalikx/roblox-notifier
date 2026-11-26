# macOS App

Native macOS menu bar app built with [`rumps`](https://github.com/jaredks/rumps) and `AppKit` (PyObjC), packaged with `py2app`.

## Setup & Run (Dev)

```bash
cd ../..   # repo root
python3 -m venv venv
source venv/bin/activate
pip install -r requirements-macos.txt
python3 platform/macos/app.py
```

## Build `.app` Bundle

Run from the repository root:

```bash
source venv/bin/activate
rm -rf build dist
python3 platform/macos/setup.py py2app
cp -R "dist/Roblox Notifier.app" /Applications/
xattr -cr "/Applications/Roblox Notifier.app"
```

## Runtime Data

Stored in `~/Library/Application Support/RobloxNotifier/`:
- `config.json` — user-modified tracked list and mute flags
- `user_id_cache.json` — cached `{username: user_id}` map
- `notifier.log` — rotating log (1 MB × 3 backups)
