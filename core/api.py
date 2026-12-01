"""Cross-platform Roblox API client and user ID cache."""

import json
import logging
import os
import urllib.error
import urllib.request

PRESENCE = {0: "Offline", 1: "Online", 2: "In game", 3: "In Studio"}
USER_AGENT = "RobloxNotifier/3.0"


def load_env_cookie(search_dirs: list = None) -> str:
    """Read .ROBLOSECURITY from OS environment or a .env file. Never logs the value."""
    cookie = os.environ.get("ROBLOSECURITY") or os.environ.get(".ROBLOSECURITY")
    if not cookie and search_dirs:
        for d in search_dirs:
            env_file = os.path.join(d, ".env")
            if os.path.isfile(env_file):
                try:
                    with open(env_file, encoding="utf-8") as f:
                        for line in f:
                            line = line.strip()
                            if not line or line.startswith("#") or "=" not in line:
                                continue
                            k, v = line.split("=", 1)
                            if k.strip() in ("ROBLOSECURITY", ".ROBLOSECURITY"):
                                cookie = v.strip().strip("'\"")
                                break
                except Exception as e:
                    logging.warning("Could not read .env: %s", e)
            if cookie:
                break
    return cookie.strip() if cookie else ""


def api_post(url: str, payload: dict, cookie: str = "") -> dict:
    """POST JSON to a Roblox endpoint; raises urllib.error.HTTPError on failure."""
    data = json.dumps(payload).encode("utf-8")
    headers = {"Content-Type": "application/json", "User-Agent": USER_AGENT}
    if cookie:
        headers["Cookie"] = f".ROBLOSECURITY={cookie}"
    req = urllib.request.Request(url, data=data, headers=headers)
    with urllib.request.urlopen(req, timeout=15) as resp:
        return json.loads(resp.read().decode("utf-8"))


def resolve_single_user(username: str, cookie: str = "") -> tuple:
    """Resolve one username -> (user_id: int, resolved_name: str). Raises ValueError if not found."""
    result = api_post(
        "https://users.roblox.com/v1/usernames/users",
        {"usernames": [username], "excludeBannedUsers": False},
        cookie,
    )
    users = result.get("data", [])
    if not users:
        raise ValueError(f"'{username}' not found on Roblox.")
    return int(users[0]["id"]), users[0]["name"]


def resolve_user_ids(usernames: list, cache_path: str, cookie: str = "") -> dict:
    """Batch resolve usernames -> {username_lower: user_id}. Uses and updates cache_path."""
    usernames_lower = [u.lower() for u in usernames]
    cached = {}

    if os.path.isfile(cache_path):
        try:
            with open(cache_path, encoding="utf-8") as f:
                cached = json.load(f)
            if "user_id" in cached or "username" in cached:
                logging.info("Old single-user cache detected — deleting and rebuilding.")
                os.remove(cache_path)
                cached = {}
            elif all(u in cached for u in usernames_lower):
                logging.info("All user IDs loaded from cache.")
                return {k: v for k, v in cached.items() if k in usernames_lower}
        except Exception as e:
            logging.warning("Cache read error: %s", e)
            cached = {}

    result = api_post(
        "https://users.roblox.com/v1/usernames/users",
        {"usernames": usernames, "excludeBannedUsers": False},
        cookie,
    )
    resolved = {}
    for entry in result.get("data", []):
        key = entry["requestedUsername"].lower()
        resolved[key] = int(entry["id"])
        logging.info("Resolved '%s' -> %d", entry["requestedUsername"], entry["id"])

    for u in usernames_lower:
        if u not in resolved:
            logging.warning("'%s' not found on Roblox — skipping.", u)

    merged = {**cached, **resolved}
    try:
        os.makedirs(os.path.dirname(cache_path), exist_ok=True)
        with open(cache_path, "w", encoding="utf-8") as f:
            json.dump(merged, f, indent=2)
    except Exception as e:
        logging.warning("Cache write error: %s", e)
    return resolved


def fetch_presences(user_ids: list, cookie: str = "") -> dict:
    """Batch-fetch presence for all IDs. Returns {user_id: presence_dict}."""
    if not user_ids:
        return {}
    result = api_post(
        "https://presence.roblox.com/v1/presence/users",
        {"userIds": user_ids},
        cookie,
    )
    return {p["userId"]: p for p in result.get("userPresences", [])}


def format_notification(display_name: str, status: int, location: str) -> tuple:
    """Return (title, subtitle, message) for an offline/online presence transition."""
    if status == 0:
        return (
            "Roblox Notifier",
            f"{display_name} is Offline",
            f"{display_name} went offline.",
        )
    if status == 2:
        game = location if location and location.lower() != "website" else "a game"
        return (
            "Roblox Notifier",
            f"{display_name} is Playing",
            f"{display_name} is playing {game}",
        )
    if status == 3:
        return (
            "Roblox Notifier",
            f"{display_name} in Studio",
            f"{display_name} is working in Roblox Studio.",
        )
    return (
        "Roblox Notifier",
        f"{display_name} is Online",
        f"{display_name} is now online on Roblox.",
    )
