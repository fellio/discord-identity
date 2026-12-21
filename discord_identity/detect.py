"""Best-effort local browser/desktop version detection."""
from __future__ import annotations

import json
import plistlib
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Optional

MACOS_APPS = {
    "chrome": ("Google Chrome.app",),
    "safari": ("Safari.app",),
    "brave": ("Brave Browser.app",),
    "firefox": ("Firefox.app",),
    "edge": ("Microsoft Edge.app",),
    "opera": ("Opera.app",),
    "vivaldi": ("Vivaldi.app",),
    "arc": ("Arc.app",),
    "chromium": ("Chromium.app",),
}

LINUX_COMMANDS = {
    "chrome": ("google-chrome", "google-chrome-stable"),
    "chromium": ("chromium", "chromium-browser"),
    "brave": ("brave-browser", "brave"),
    "firefox": ("firefox",),
    "edge": ("microsoft-edge", "microsoft-edge-stable"),
    "opera": ("opera",),
    "vivaldi": ("vivaldi-stable", "vivaldi"),
}

DESKTOP_APPS = {
    "stable": ("Discord.app", "discord", "Discord"),
    "ptb": ("Discord PTB.app", "discordptb", "DiscordPTB"),
    "canary": ("Discord Canary.app", "discordcanary", "DiscordCanary"),
    "development": ("Discord Development.app", "discorddevelopment", "DiscordDevelopment"),
}


def _version_from_text(text: str) -> Optional[str]:
    match = re.search(r"(\d+\.\d+(?:\.\d+)*)", text)
    return match.group(1) if match else None


def _macos_app_version(app_name: str) -> Optional[str]:
    for base in (Path("/Applications"), Path.home() / "Applications"):
        plist = base / app_name / "Contents" / "Info.plist"
        try:
            data = plistlib.loads(plist.read_bytes())
        except Exception:
            continue
        version = data.get("CFBundleShortVersionString")
        if isinstance(version, str) and version:
            return version
    return None


def detect_browser_version(browser: str) -> Optional[str]:
    """Detect the locally installed version of a browser (best effort)."""
    browser = browser.lower()
    if sys.platform == "darwin":
        for app_name in MACOS_APPS.get(browser, ()):
            version = _macos_app_version(app_name)
            if version:
                return version
        return None
    for command in LINUX_COMMANDS.get(browser, ()):
        executable = shutil.which(command)
        if not executable:
            continue
        try:
            output = subprocess.check_output(
                [executable, "--version"], stderr=subprocess.STDOUT, text=True, timeout=5
            )
        except Exception:
            continue
        version = _version_from_text(output)
        if version:
            return version
    return None


def detect_desktop_version(channel: str = "stable") -> Optional[str]:
    """Detect an installed Discord desktop app version (Electron app-* dirs)."""
    channel = channel.lower()
    if sys.platform == "darwin":
        for app_name in DESKTOP_APPS.get(channel, ()):
            version = _macos_app_version(app_name)
            if version:
                return version
        support = Path.home() / "Library" / "Application Support"
        patterns = {
            "stable": ("discord", "app-*"),
            "ptb": ("discordptb", "app-*"),
            "canary": ("discordcanary", "app-*"),
            "development": ("discorddevelopment", "app-*"),
        }
        folder, pattern = patterns.get(channel, patterns["stable"])
        for path in (support / folder).glob(pattern):
            if path.is_dir():
                match = re.search(r"app-([0-9.]+)", path.name)
                if match:
                    return match.group(1)
    return None


def detect_all() -> dict[str, Optional[str]]:
    result: dict[str, Optional[str]] = {}
    for browser in MACOS_APPS:
        result[browser] = detect_browser_version(browser)
    for channel in DESKTOP_APPS:
        result[f"discord-desktop-{channel}"] = detect_desktop_version(channel)
    return result


def detect_json() -> str:
    return json.dumps(detect_all(), indent=2, ensure_ascii=False)
