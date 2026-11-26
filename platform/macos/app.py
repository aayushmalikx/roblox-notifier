#!/usr/bin/env python3
"""
Roblox Notifier — macOS Menu Bar App (rumps + AppKit)
Uses the cross-platform core package for API calls, config, and polling.
"""

import logging
from logging.handlers import RotatingFileHandler
import os
import subprocess
import sys
import threading

# Ensure repo root is on sys.path when running directly from platform/macos/
_HERE = os.path.dirname(os.path.abspath(__file__))
_ROOT = os.path.normpath(os.path.join(_HERE, "..", ".."))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

import objc
import AppKit
import rumps

from core.api import PRESENCE, load_env_cookie, resolve_single_user
from core.config import get_app_data_dir, load_config, locate_config, save_config
from core.notifier import PresenceMonitor

# ── Paths ─────────────────────────────────────────────────────────────────────
APP_SUPPORT = get_app_data_dir("RobloxNotifier")
LOG_PATH    = os.path.join(APP_SUPPORT, "notifier.log")
CACHE_PATH  = os.path.join(APP_SUPPORT, "user_id_cache.json")
USER_CONFIG = os.path.join(APP_SUPPORT, "config.json")

CONFIG_FALLBACKS = [
    os.path.join(_ROOT, "config.json"),
    os.path.join(_HERE, "config.json"),
    os.path.normpath(os.path.join(_HERE, "..", "Resources", "config.json")),
]

STATUS_COLORS = {
    0: AppKit.NSColor.secondaryLabelColor,
    1: AppKit.NSColor.systemGreenColor,
    2: AppKit.NSColor.systemBlueColor,
    3: AppKit.NSColor.systemOrangeColor,
}

WIN_W = 440
ROW_H = 40
PAD   = 14


def _setup_logging():
    root = logging.getLogger()
    root.setLevel(logging.INFO)
    if root.handlers:
        return
    fmt = logging.Formatter("%(asctime)s [%(levelname)s] %(message)s",
                            datefmt="%Y-%m-%d %H:%M:%S")
    fh = RotatingFileHandler(LOG_PATH, maxBytes=1_000_000, backupCount=3,
                             encoding="utf-8")
    fh.setFormatter(fmt)
    root.addHandler(fh)
    if sys.stdout:
        try:
            if sys.stdout.fileno() >= 0:
                ch = logging.StreamHandler(sys.stdout)
                ch.setFormatter(fmt)
                root.addHandler(ch)
        except Exception:
            pass


_setup_logging()


# ─────────────────────────────────────────────────────────────────────────────
# Manage Users Window
# ─────────────────────────────────────────────────────────────────────────────

def _make_separator(x, y, w):
    box = AppKit.NSBox.alloc().initWithFrame_(AppKit.NSMakeRect(x, y, w, 1))
    box.setBoxType_(AppKit.NSBoxSeparator)
    return box


def _make_label(text, x, y, w, h, size=13, bold=False, color=None):
    lbl = AppKit.NSTextField.labelWithString_(text)
    lbl.setFrame_(AppKit.NSMakeRect(x, y, w, h))
    font = (AppKit.NSFont.boldSystemFontOfSize_(size) if bold
            else AppKit.NSFont.systemFontOfSize_(size))
    lbl.setFont_(font)
    if color:
        lbl.setTextColor_(color)
    return lbl


class _ManageDelegate(AppKit.NSObject):
    """Owns all UI elements in the Manage Users window and handles actions."""

    @objc.python_method
    def setup(self, app_ref):
        self._app         = app_ref
        self._window      = None
        self._scroll_view = None
        self._scroll_doc  = None
        self._add_field   = None
        self._add_btn     = None
        self._status_lbl  = None
        self._list_h      = 0
        self._row_views   = []
        self._tag_map     = {}
        return self

    @objc.python_method
    def build_window(self):
        n = max(1, len(self._app.monitor.users))
        self._list_h = max(ROW_H * 2, min(ROW_H * 6, n * ROW_H))

        done_area  = PAD + 28 + PAD
        sep_bottom = 1 + PAD
        add_area   = 24 + 6 + 18 + PAD
        sep_mid    = 1 + PAD
        list_area  = self._list_h + PAD
        sep_top    = 1 + PAD
        title_area = 22 + PAD

        win_h = done_area + sep_bottom + add_area + sep_mid + list_area + sep_top + title_area

        frame = AppKit.NSMakeRect(0, 0, WIN_W, win_h)
        style = AppKit.NSWindowStyleMaskTitled | AppKit.NSWindowStyleMaskClosable
        self._window = AppKit.NSWindow.alloc().initWithContentRect_styleMask_backing_defer_(
            frame, style, AppKit.NSBackingStoreBuffered, False)
        self._window.setTitle_("Roblox Notifier — Manage Users")
        self._window.setLevel_(AppKit.NSFloatingWindowLevel)
        self._window.center()
        self._window.setDelegate_(self)

        cv = self._window.contentView()
        y = PAD

        done_btn = AppKit.NSButton.alloc().initWithFrame_(
            AppKit.NSMakeRect(WIN_W // 2 - 50, y, 100, 28))
        done_btn.setTitle_("Done")
        done_btn.setBezelStyle_(AppKit.NSBezelStyleRounded)
        done_btn.setKeyEquivalent_("\r")
        done_btn.setTarget_(self)
        done_btn.setAction_("closeWin:")
        cv.addSubview_(done_btn)
        y += 28 + PAD

        cv.addSubview_(_make_separator(0, y, WIN_W))
        y += 1 + PAD

        self._status_lbl = _make_label(
            "", PAD, y, WIN_W - PAD * 2, 16, size=11,
            color=AppKit.NSColor.secondaryLabelColor())
        cv.addSubview_(self._status_lbl)
        y += 18 + 6

        self._add_field = AppKit.NSTextField.alloc().initWithFrame_(
            AppKit.NSMakeRect(PAD, y, WIN_W - PAD * 2 - 68, 24))
        self._add_field.setPlaceholderString_("Add a Roblox username…")
        self._add_field.setBezeled_(True)
        self._add_field.setDrawsBackground_(True)
        self._add_field.setTarget_(self)
        self._add_field.setAction_("addUser:")
        cv.addSubview_(self._add_field)

        add_btn = AppKit.NSButton.alloc().initWithFrame_(
            AppKit.NSMakeRect(WIN_W - PAD - 64, y - 1, 64, 26))
        add_btn.setTitle_("Add")
        add_btn.setBezelStyle_(AppKit.NSBezelStyleRounded)
        add_btn.setTarget_(self)
        add_btn.setAction_("addUser:")
        cv.addSubview_(add_btn)
        self._add_btn = add_btn
        y += 24 + PAD

        cv.addSubview_(_make_separator(0, y, WIN_W))
        y += 1 + PAD

        sv_frame = AppKit.NSMakeRect(0, y, WIN_W, self._list_h)
        self._scroll_view = AppKit.NSScrollView.alloc().initWithFrame_(sv_frame)
        self._scroll_view.setHasVerticalScroller_(True)
        self._scroll_view.setAutohidesScrollers_(True)
        self._scroll_view.setBorderType_(AppKit.NSNoBorder)

        content_h = max(self._list_h, n * ROW_H)
        self._scroll_doc = AppKit.NSView.alloc().initWithFrame_(
            AppKit.NSMakeRect(0, 0, WIN_W, content_h))
        self._scroll_view.setDocumentView_(self._scroll_doc)
        cv.addSubview_(self._scroll_view)
        y += self._list_h + PAD

        cv.addSubview_(_make_separator(0, y, WIN_W))
        y += 1 + PAD

        cv.addSubview_(_make_label(
            "Tracked Users", PAD, y, WIN_W - PAD * 2, 20, size=14, bold=True))

        self._rebuild_rows()

        self._window.makeKeyAndOrderFront_(None)
        AppKit.NSApp.activateIgnoringOtherApps_(True)
        return self._window

    @objc.python_method
    def _rebuild_rows(self):
        for v in self._row_views:
            v.removeFromSuperview()
        self._row_views.clear()
        self._tag_map.clear()

        with self._app.monitor.users_lock:
            users = list(self._app.monitor.users.items())

        n = len(users)
        content_h = max(self._list_h, n * ROW_H)
        self._scroll_doc.setFrame_(AppKit.NSMakeRect(0, 0, WIN_W, content_h))

        for i, (key, udata) in enumerate(users):
            row_y = content_h - (i + 1) * ROW_H
            row = AppKit.NSView.alloc().initWithFrame_(
                AppKit.NSMakeRect(0, row_y, WIN_W, ROW_H))

            if i % 2 == 1:
                row.setWantsLayer_(True)
                row.layer().setBackgroundColor_(
                    AppKit.NSColor.alternatingContentBackgroundColors()[1].CGColor())

            is_muted = key in self._app.monitor.muted
            cb = AppKit.NSButton.alloc().initWithFrame_(
                AppKit.NSMakeRect(PAD, (ROW_H - 18) // 2, 190, 18))
            cb.setButtonType_(AppKit.NSButtonTypeSwitch)
            dname = udata.get("display_name", key)
            cb.setTitle_(dname)
            cb.setState_(AppKit.NSControlStateValueOff if is_muted
                         else AppKit.NSControlStateValueOn)
            cb.setTag_(i)
            cb.setTarget_(self)
            cb.setAction_("toggleMute:")
            if udata.get("user_id") is None:
                cb.setEnabled_(False)
            row.addSubview_(cb)

            curr = udata.get("last_status")
            if curr is not None:
                badge_txt = PRESENCE.get(curr, "?")
                color_fn  = STATUS_COLORS.get(curr, AppKit.NSColor.secondaryLabelColor)
                badge = _make_label(
                    badge_txt, 210, (ROW_H - 14) // 2, 80, 14, size=11,
                    color=color_fn())
                row.addSubview_(badge)
            elif udata.get("user_id") is None:
                badge = _make_label(
                    "resolving…", 210, (ROW_H - 14) // 2, 90, 14, size=11,
                    color=AppKit.NSColor.secondaryLabelColor())
                row.addSubview_(badge)

            rm = AppKit.NSButton.alloc().initWithFrame_(
                AppKit.NSMakeRect(WIN_W - PAD - 70, (ROW_H - 22) // 2, 70, 22))
            rm.setTitle_("Remove")
            rm.setBezelStyle_(AppKit.NSBezelStyleInline)
            rm.setTag_(i)
            rm.setTarget_(self)
            rm.setAction_("removeUser:")
            row.addSubview_(rm)

            if i < n - 1:
                row.addSubview_(_make_separator(0, 0, WIN_W))

            self._scroll_doc.addSubview_(row)
            self._row_views.append(row)
            self._tag_map[i] = key

    def toggleMute_(self, sender):
        key = self._tag_map.get(sender.tag())
        if key is None:
            return
        if sender.state() == AppKit.NSControlStateValueOn:
            self._app.monitor.muted.discard(key)
            logging.info("Notifications enabled for %s", key)
        else:
            self._app.monitor.muted.add(key)
            logging.info("Notifications muted for %s", key)
        self._app.persist_config()
        self._app.post_to_main(self._app.update_status_labels)

    objc.selector(toggleMute_, signature=b"v@:@")

    def removeUser_(self, sender):
        key = self._tag_map.get(sender.tag())
        if key is None:
            return
        dname = self._app.monitor.users.get(key, {}).get("display_name", key)
        self._app.remove_user(key)
        self._rebuild_rows()
        self._status_lbl.setStringValue_(f"Removed {dname}")

    objc.selector(removeUser_, signature=b"v@:@")

    def addUser_(self, sender):
        username = self._add_field.stringValue().strip()
        if not username:
            return
        if username.lower() in self._app.monitor.users:
            self._status_lbl.setStringValue_(f"{username} is already tracked.")
            return

        self._add_field.setEnabled_(False)
        self._add_btn.setEnabled_(False)
        self._status_lbl.setStringValue_(f"Resolving {username}...")

        app_ref  = self._app
        delegate = self
        cookie   = app_ref.monitor.cookie

        def _resolve():
            try:
                uid, resolved = resolve_single_user(username, cookie)

                def _ok(_):
                    app_ref.add_user(username, uid, resolved)
                    delegate._add_field.setStringValue_("")
                    delegate._add_field.setEnabled_(True)
                    delegate._add_btn.setEnabled_(True)
                    delegate._status_lbl.setStringValue_(f"Added {resolved} ✓")
                    delegate._rebuild_rows()
                rumps.Timer(_ok, 0).start()

            except ValueError as e:
                def _nf(_):
                    delegate._add_field.setEnabled_(True)
                    delegate._add_btn.setEnabled_(True)
                    delegate._status_lbl.setStringValue_(str(e))
                rumps.Timer(_nf, 0).start()
            except Exception as e:
                def _err(_):
                    delegate._add_field.setEnabled_(True)
                    delegate._add_btn.setEnabled_(True)
                    delegate._status_lbl.setStringValue_(f"Error: {e}")
                rumps.Timer(_err, 0).start()

        threading.Thread(target=_resolve, daemon=True).start()

    objc.selector(addUser_, signature=b"v@:@")

    def closeWin_(self, sender):
        self._window.close()

    objc.selector(closeWin_, signature=b"v@:@")

    def windowWillClose_(self, notification):
        ManageUsersWindow._instance = None

    objc.selector(windowWillClose_, signature=b"v@:@")


class ManageUsersWindow:
    _instance = None

    @classmethod
    def show(cls, app_ref):
        if cls._instance is not None:
            win = cls._instance._window
            if win is not None and win.isVisible():
                win.makeKeyAndOrderFront_(None)
                AppKit.NSApp.activateIgnoringOtherApps_(True)
                return
        delegate = _ManageDelegate.alloc().init()
        delegate.setup(app_ref)
        delegate.build_window()
        cls._instance = delegate

    @classmethod
    def refresh_if_open(cls):
        if cls._instance is not None:
            win = cls._instance._window
            if win is not None and win.isVisible():
                cls._instance._rebuild_rows()


# ─────────────────────────────────────────────────────────────────────────────
# Menu Bar Application
# ─────────────────────────────────────────────────────────────────────────────

class RobloxNotifierApp(rumps.App):
    def __init__(self):
        super().__init__("🎮", quit_button=None)

        self._menu_items: dict = {}

        self._pause_item  = rumps.MenuItem("Pause",         callback=self.toggle_pause)
        self._manage_item = rumps.MenuItem("Manage Users…", callback=self.open_manage)
        self._log_item    = rumps.MenuItem("Open log",      callback=self.open_log)
        self._quit_item   = rumps.MenuItem("Quit",          callback=self.quit_app)

        self.menu = [
            rumps.MenuItem("⏳ Starting…", callback=None),
            None,
            self._pause_item,
            self._manage_item,
            self._log_item,
            None,
            self._quit_item,
        ]

        cfg = load_config(locate_config(USER_CONFIG, CONFIG_FALLBACKS))
        raw = cfg.get("usernames") or cfg.get("username")
        if isinstance(raw, str):
            raw = [raw]
        usernames = [u.strip() for u in (raw or []) if u.strip()]
        muted = {m.lower() for m in cfg.get("muted", [])}
        poll_interval = int(cfg.get("poll_interval_seconds", 45))
        cookie = load_env_cookie([_ROOT, _HERE])

        self.monitor = PresenceMonitor(
            cache_path=CACHE_PATH,
            poll_interval=poll_interval,
            cookie=cookie,
            on_ready=self._on_monitor_ready,
            on_update=self._on_monitor_update,
            on_notify=self._send_notification,
            on_error=self._on_monitor_error,
        )
        self.monitor.start(usernames, muted=muted)

    # ── Callbacks from PresenceMonitor (may run on background thread) ─────────
    def _on_monitor_ready(self):
        done = threading.Event()
        self.post_to_main(lambda _: (self._rebuild_menu_rows(), done.set()))
        done.wait(timeout=5)

    def _on_monitor_update(self):
        self.post_to_main(self.update_status_labels)
        self.post_to_main(lambda _: ManageUsersWindow.refresh_if_open())

    def _on_monitor_error(self, msg: str):
        self.post_to_main(lambda _: self._set_error_menu(f"⚠ {msg}"))

    # ── Config & Cache persistence ────────────────────────────────────────────
    def persist_config(self):
        with self.monitor.users_lock:
            usernames = [v["display_name"] for v in self.monitor.users.values()]
            muted     = list(self.monitor.muted)
            cache     = {k: v["user_id"] for k, v in self.monitor.users.items()
                         if v.get("user_id")}
        cfg = load_config(locate_config(USER_CONFIG, CONFIG_FALLBACKS))
        cfg["usernames"] = usernames
        cfg["muted"]     = muted
        save_config(USER_CONFIG, cfg)
        try:
            import json
            with open(CACHE_PATH, "w", encoding="utf-8") as f:
                json.dump(cache, f, indent=2)
        except Exception as e:
            logging.warning("Cache flush error: %s", e)

    def add_user(self, username: str, user_id: int, display_name: str):
        self.monitor.add_user(username, user_id, display_name)
        logging.info("Added %s (ID %d) to tracking", display_name, user_id)
        self.persist_config()
        self._rebuild_menu_rows()

    def remove_user(self, key: str):
        self.monitor.remove_user(key)
        logging.info("Removed %s from tracking", key)
        self.persist_config()
        self._rebuild_menu_rows()

    # ── Menu helpers (main thread) ────────────────────────────────────────────
    def post_to_main(self, fn):
        rumps.Timer(fn, 0).start()

    def _format_row(self, key: str, udata: dict) -> str:
        dname = udata.get("display_name", key)
        curr  = udata.get("last_status")
        ts    = udata.get("last_checked", "—")
        loc   = udata.get("last_location", "")
        icon  = "🔕 " if key in self.monitor.muted else ""

        if curr is None:
            status = "resolving…"
        elif curr == 2 and loc and loc.lower() != "website":
            status = f"In game: {loc}"
        else:
            status = PRESENCE.get(curr, f"? ({curr})")
        return f"{icon}👤 {dname}: {status}  🕐 {ts}"

    def _rebuild_menu_rows(self):
        with self.monitor.users_lock:
            users_snapshot = list(self.monitor.users.items())

        self._menu_items.clear()
        new_menu = []
        for key, udata in users_snapshot:
            mi = rumps.MenuItem(self._format_row(key, udata), callback=None)
            self._menu_items[key] = mi
            new_menu.append(mi)

        new_menu += [
            None,
            self._pause_item,
            self._manage_item,
            self._log_item,
            None,
            self._quit_item,
        ]
        self.menu = new_menu

    def update_status_labels(self, _=None):
        with self.monitor.users_lock:
            users_snapshot = list(self.monitor.users.items())
        for key, udata in users_snapshot:
            mi = self._menu_items.get(key)
            if mi is not None:
                mi.title = self._format_row(key, udata)

    def _set_error_menu(self, msg: str):
        self.menu = [
            rumps.MenuItem(msg, callback=None),
            None,
            self._log_item,
            None,
            self._quit_item,
        ]

    # ── Notifications ─────────────────────────────────────────────────────────
    def _send_notification(self, title: str, subtitle: str, message: str):
        logging.info("Notification -> %s | %s", subtitle, message)
        safe = lambda s: s.replace("\\", "\\\\").replace('"', '\\"')
        script = (f'display notification "{safe(message)}" '
                  f'with title "{safe(title)}" subtitle "{safe(subtitle)}"')
        try:
            subprocess.run(["osascript", "-e", script], capture_output=True, check=False)
        except Exception as e:
            logging.error("osascript error: %s", e)

    # ── Menu callbacks ────────────────────────────────────────────────────────
    def toggle_pause(self, _):
        self.monitor.paused = not self.monitor.paused
        self._pause_item.title = "Resume" if self.monitor.paused else "Pause"
        logging.info("Polling %s", "paused" if self.monitor.paused else "resumed")

    def open_manage(self, _):
        ManageUsersWindow.show(self)

    def open_log(self, _):
        try:
            subprocess.run(["open", LOG_PATH], check=False)
        except Exception as e:
            logging.error("Could not open log: %s", e)

    def quit_app(self, _):
        logging.info("Quit requested — stopping poll thread…")
        self.monitor.stop(timeout=3)
        logging.info("Roblox Notifier stopped.")
        rumps.quit_application()


def main():
    _setup_logging()
    logging.info("Roblox Notifier v3 starting — log -> %s", LOG_PATH)
    RobloxNotifierApp().run()


if __name__ == "__main__":
    main()
