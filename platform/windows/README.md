# Windows Support (Planned)

Windows support is not implemented yet, but the `core/` package (`core/api.py`, `core/config.py`, `core/notifier.py`) is 100% pure Python and already cross-platform.

## How to Contribute a Windows Frontend

1. Create `platform/windows/app.py` using:
   - [`pystray`](https://github.com/moses-palmer/pystray) for the system tray icon
   - [`winotify`](https://github.com/versa-syah/winotify) or `plyer` for native Windows toast notifications
   - `tkinter` or `PyQt6` for the **Manage Users** window
2. Hook into `core.notifier.PresenceMonitor` (`on_ready`, `on_update`, `on_notify`, `on_error`).
3. Add `requirements-windows.txt` and a PyInstaller spec if packaging as `.exe`.

See [CONTRIBUTING.md](../../CONTRIBUTING.md) for details.
