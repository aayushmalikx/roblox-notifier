# Contributing to Roblox Notifier

Contributions are welcome! The codebase is split into two layers so platform frontends stay small and decoupled:

- **`core/`** — Pure Python (standard library only). Contains Roblox API calls (`core/api.py`), cross-platform config/data-dir helpers (`core/config.py`), and the background polling engine (`core/notifier.py`).
- **`platform/<os>/`** — Native UI & notification integration.

## Adding a Platform (e.g. Windows / Linux)

1. Create `platform/<os>/app.py`.
2. Instantiate `core.notifier.PresenceMonitor` and pass callbacks:
   - `on_ready()` — called once user IDs are resolved
   - `on_update()` — called after each poll cycle
   - `on_notify(title, subtitle, message)` — called when a non-muted user transitions from Offline (`0`) to Online (`1`), In Game (`2`), or In Studio (`3`)
   - `on_error(message)` — called on fatal startup errors
3. Keep any platform-specific dependencies in `requirements-<os>.txt`.
4. Do not log or persist `.ROBLOSECURITY` cookies outside `.env`.

## Pull Request Checklist

- Keep `core/` free of OS-specific or third-party UI imports.
- Test locally before opening a PR.
- Update the relevant README if adding new configuration options.
