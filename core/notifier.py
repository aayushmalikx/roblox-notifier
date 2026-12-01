"""Cross-platform polling loop for Roblox presence monitoring."""

from datetime import datetime
import logging
import threading
import time
import urllib.error

from core.api import fetch_presences, format_notification, resolve_user_ids


class PresenceMonitor:
    """
    Background polling engine independent of any UI toolkit.
    UI layers (macOS rumps, Windows pystray, CLI) hook into callbacks.
    """

    def __init__(
        self,
        cache_path: str,
        poll_interval: int = 45,
        cookie: str = "",
        on_ready=None,
        on_update=None,
        on_notify=None,
        on_error=None,
    ):
        self.cache_path = cache_path
        self.poll_interval = poll_interval
        self.cookie = cookie
        self.on_ready = on_ready
        self.on_update = on_update
        self.on_notify = on_notify
        self.on_error = on_error

        self.paused = False
        self.users_lock = threading.Lock()
        self.users: dict = {}
        self.muted: set = set()

        self._stop_event = threading.Event()
        self._thread = None

    def start(self, usernames: list, muted: set = None):
        """Start the background polling thread."""
        self.muted = {m.lower() for m in (muted or [])}
        self._stop_event.clear()
        self._thread = threading.Thread(
            target=self._run, args=(usernames,), daemon=True
        )
        self._thread.start()

    def stop(self, timeout: float = 3.0):
        """Signal the polling thread to stop and wait briefly."""
        self._stop_event.set()
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=timeout)

    def add_user(self, username: str, user_id: int, display_name: str):
        key = username.lower()
        with self.users_lock:
            if key in self.users:
                return
            self.users[key] = {
                "user_id": user_id,
                "display_name": display_name or username,
                "last_status": None,
                "last_checked": "—",
                "last_location": "",
            }

    def remove_user(self, key: str):
        with self.users_lock:
            self.users.pop(key, None)
            self.muted.discard(key)

    def _interruptible_sleep(self, seconds: float):
        end = time.monotonic() + seconds
        while time.monotonic() < end and not self._stop_event.is_set():
            time.sleep(0.5)

    def _run(self, usernames: list):
        if not usernames:
            logging.warning("No usernames configured.")
            if self.on_ready:
                self.on_ready()
        else:
            backoff = 10
            id_map = {}
            while not self._stop_event.is_set():
                try:
                    id_map = resolve_user_ids(usernames, self.cache_path, self.cookie)
                    break
                except (urllib.error.HTTPError, urllib.error.URLError) as e:
                    code = getattr(e, "code", "?")
                    logging.warning("Error resolving IDs (HTTP %s) — backoff %ds", code, backoff)
                    self._interruptible_sleep(backoff)
                    backoff = min(backoff * 2, 300)
                except Exception as e:
                    logging.error("Cannot resolve IDs: %s", e)
                    if self.on_error:
                        self.on_error(str(e))
                    return

            if self._stop_event.is_set():
                return

            with self.users_lock:
                for name in usernames:
                    key = name.lower()
                    uid = id_map.get(key)
                    if uid is None:
                        continue
                    self.users[key] = {
                        "user_id": uid,
                        "display_name": name,
                        "last_status": None,
                        "last_checked": "—",
                        "last_location": "",
                    }

            if self.on_ready:
                self.on_ready()

            logging.info(
                "Tracking %d user(s) every %ds: %s",
                len(self.users),
                self.poll_interval,
                ", ".join(f"{v['display_name']}({v['user_id']})" for v in self.users.values()),
            )

        backoff = 10
        while not self._stop_event.is_set():
            if self.paused:
                self._interruptible_sleep(2)
                continue

            with self.users_lock:
                user_ids = [v["user_id"] for v in self.users.values() if v.get("user_id")]

            if not user_ids:
                self._interruptible_sleep(5)
                continue

            now_str = datetime.now().strftime("%H:%M:%S")
            try:
                presences = fetch_presences(user_ids, self.cookie)
                notifications = []
                backoff = 10

                with self.users_lock:
                    for key, udata in self.users.items():
                        uid = udata.get("user_id")
                        if uid is None:
                            continue
                        p = presences.get(uid, {})
                        curr = p.get("userPresenceType", 0)
                        loc = p.get("lastLocation", "").strip()
                        prev = udata["last_status"]

                        udata["last_status"] = curr
                        udata["last_checked"] = now_str
                        udata["last_location"] = loc

                        went_online = prev == 0 and curr in (1, 2, 3)
                        went_offline = prev in (1, 2, 3) and curr == 0
                        if (went_online or went_offline) and key not in self.muted:
                            notifications.append(
                                format_notification(udata["display_name"], curr, loc)
                            )

                if self.on_update:
                    self.on_update()

                if self.on_notify:
                    for title, subtitle, message in notifications:
                        self.on_notify(title, subtitle, message)

            except urllib.error.HTTPError as e:
                if e.code == 429:
                    logging.warning("Presence API 429 — backoff %ds", backoff)
                    self._interruptible_sleep(backoff)
                    backoff = min(backoff * 2, 300)
                    continue
                elif e.code in (401, 403):
                    logging.error("Presence API HTTP %d — a .ROBLOSECURITY cookie may be needed.", e.code)
                else:
                    logging.warning("HTTP %d: %s", e.code, e.reason)
            except urllib.error.URLError as e:
                logging.warning("Network error: %s", e.reason)
            except Exception as e:
                logging.error("Unexpected poll error: %s", e, exc_info=True)

            self._interruptible_sleep(self.poll_interval)
