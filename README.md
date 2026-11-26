# Roblox Notifier

![Platform](https://img.shields.io/badge/platform-macOS-lightgrey)
![Python](https://img.shields.io/badge/python-3.9%2B-blue)
![License](https://img.shields.io/badge/license-MIT-green)

A lightweight **macOS menu bar app** that monitors one or more Roblox users and sends a native notification the moment any of them transitions from **Offline → Online / In Game / In Studio**.

Lives cleanly in the menu bar (`🎮`, no Dock icon) and includes a native **Manage Users** window to add, remove, or mute notifications per user on the fly.

> **Platform note:** Currently **macOS-only** (`rumps` + `AppKit` + `py2app`). The `core/` polling and API layer is 100% pure Python and structured for future Windows/Linux frontends — see [platform/windows/README.md](platform/windows/README.md).

---

## Features

- **Multi-user tracking** — resolves all usernames and polls presence in single batch API requests
- **Smart notifications** — alerts only on `Offline → Online / In Game / In Studio` transitions (includes game name when playing)
- **Manage Users UI** — native macOS window to add, remove, or mute/unmute individual users without editing JSON
- **Menu bar controls** — live status + last checked time per user, Pause/Resume, Open log, Quit
- **Resilient** — exponential backoff on HTTP 429 rate limits & network drops, rotating logs, local user ID cache
- **No cookie required** — works unauthenticated for public presence; optional `.ROBLOSECURITY` support via `.env`

---

## Project Structure

```
roblox-notifier/
├── core/                   # Pure Python (cross-platform)
│   ├── api.py              # Roblox API client & user ID cache
│   ├── config.py           # Cross-platform config & app data paths
│   └── notifier.py         # Background PresenceMonitor polling engine
├── platform/
│   ├── macos/              # macOS menu bar frontend (rumps + AppKit)
│   │   ├── app.py
│   │   ├── setup.py        # py2app bundle config
│   │   └── README.md
│   └── windows/            # Future Windows frontend placeholder
│       └── README.md
├── config.json             # Default usernames & poll interval
├── requirements-macos.txt
├── CONTRIBUTING.md
└── LICENSE
```

---

## Quick Start (macOS)

### 1. Clone & install dependencies

```bash
git clone https://github.com/<your-username>/roblox-notifier.git
cd roblox-notifier
python3 -m venv venv
source venv/bin/activate
pip install -r requirements-macos.txt
```

### 2. Configure [`config.json`](config.json)

```json
{
  "usernames": ["dimencreas77", "deltavectorx"],
  "poll_interval_seconds": 45
}
```

### 3. Run from terminal or build `.app`

**Run directly:**
```bash
python3 platform/macos/app.py
```

**Build standalone `Roblox Notifier.app`:**
```bash
rm -rf build dist
python3 platform/macos/setup.py py2app
cp -R "dist/Roblox Notifier.app" /Applications/
xattr -cr "/Applications/Roblox Notifier.app"
open "/Applications/Roblox Notifier.app"
```

---

## Optional: Private Presence Cookie

If a user restricts their online status to friends only, copy `.env.example` to `.env` and add your `.ROBLOSECURITY` cookie:

```env
ROBLOSECURITY=your_cookie_here
```

The cookie is sent only to Roblox's API in the `Cookie` header and is never logged or printed.

---

## License

[MIT](LICENSE)
