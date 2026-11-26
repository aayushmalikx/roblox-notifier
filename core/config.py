"""Cross-platform configuration and path helpers."""

import json
import logging
import os
import sys


def get_app_data_dir(app_name: str = "RobloxNotifier") -> str:
    """Return the OS-appropriate user data directory and ensure it exists."""
    if sys.platform == "darwin":
        base = os.path.expanduser("~/Library/Application Support")
    elif sys.platform == "win32":
        base = os.environ.get("APPDATA") or os.path.expanduser("~")
    else:
        base = os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share")
    path = os.path.join(base, app_name)
    os.makedirs(path, exist_ok=True)
    return path


def locate_config(user_config_path: str, fallback_paths: list = None) -> str:
    """Prefer user-editable config in app data; fall back to bundled/repo paths."""
    if os.path.isfile(user_config_path):
        return user_config_path
    for p in (fallback_paths or []):
        if os.path.isfile(p):
            return p
    return user_config_path


def load_config(path: str) -> dict:
    """Load JSON config from path, returning defaults on failure."""
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except Exception as e:
        logging.error("Failed to load config from %s: %s", path, e)
        return {"usernames": [], "muted": [], "poll_interval_seconds": 45}


def save_config(path: str, cfg: dict) -> None:
    """Persist config dictionary to path."""
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(cfg, f, indent=2)
        logging.info("Config saved -> %s", path)
    except Exception as e:
        logging.error("Failed to save config: %s", e)
