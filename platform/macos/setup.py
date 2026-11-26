"""
py2app setup script for Roblox Notifier macOS menu bar app.
Run from repo root:
    python3 platform/macos/setup.py py2app
"""
import os
import sys
from setuptools import setup

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, "..", ".."))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

APP  = [os.path.join(HERE, "app.py")]
DATA = [os.path.join(ROOT, "config.json")]

OPTIONS = {
    "argv_emulation": False,
    "plist": {
        "CFBundleName":               "Roblox Notifier",
        "CFBundleDisplayName":        "Roblox Notifier",
        "CFBundleIdentifier":         "com.notifier.roblox",
        "CFBundleVersion":            "1.0.0",
        "CFBundleShortVersionString": "1.0",
        "LSUIElement":                True,
        "NSUserNotificationUsageDescription":
            "Roblox Notifier uses notifications to alert you when a user comes online.",
    },
    "packages": ["rumps", "core"],
    "includes": [
        "objc",
        "Foundation",
        "AppKit",
        "urllib.request",
        "urllib.error",
        "logging.handlers",
    ],
    "resources": DATA,
}

setup(
    name="Roblox Notifier",
    app=APP,
    data_files=[],
    options={"py2app": OPTIONS},
    setup_requires=["py2app"],
)
