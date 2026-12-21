"""Catalog of Discord client identity profiles.

Every profile is a template matching a real token source. Use the profile that
matches where the token was minted. For exact versions (especially mobile
apps), pass overrides or use fetch.refresh_profile().
"""
from __future__ import annotations

import re
from typing import Any, Optional

from .models import Profile
from .properties import (
    chromium_client_hints,
    firefox_client_hints,
    safari_client_hints,
)

WEB_BUILD_NUMBER = 698700

# Current fallbacks (Dec 2026). fetch.refresh_profile() can refresh most of these.
CHROME_MAJOR = {
    "windows": 160,
    "macos": 160,
    "linux": 159,
    "android": 160,
}
BRAVE_MAJOR = {
    "windows": 159,
    "macos": 159,
    "linux": 159,
    "android": 159,
}
FIREFOX_VERSION = "162.0"
EDGE_VERSION = {
    "windows": "159.0.4402.72",
    "macos": "159.0.4402.72",
    "linux": "159.0.4402.72",
    "android": "158.0.4370.61",
}
SAFARI_VERSION = {"macos": "26.0", "ios": "18.6"}
OPERA_CHROMIUM = "160"
OPERA_VERSION = "142.0.6098.45"
VIVALDI_CHROMIUM = "160"
SAMSUNG_INTERNET_VERSION = "30.0"
SAMSUNG_CHROMIUM = "143"
CHROMIUM_VERSION = "160"

APP_VERSIONS: dict[tuple[str, str], str] = {
    ("stable", "windows"): "1.0.9275",
    ("stable", "macos"): "0.0.429",
    ("stable", "linux"): "1.0.176",
    ("ptb", "windows"): "1.0.1241",
    ("ptb", "macos"): "0.0.280",
    ("ptb", "linux"): "1.0.236",
    ("canary", "windows"): "1.0.1441",
    ("canary", "macos"): "0.0.1677",
    ("canary", "linux"): "1.0.2596",
    ("development", "windows"): "1.0.1065",
    ("development", "macos"): "1.0.1069",
    ("development", "linux"): "1.0.1049",
}

PHOENIX_VERSIONS: dict[tuple[str, str], str] = {
    ("stable", "windows"): "2.0.101989",
    ("stable", "macos"): "2.0.101989",
    ("stable", "linux"): "2.0.101989",
    ("ptb", "windows"): "2.0.101966",
    ("ptb", "macos"): "2.0.101966",
    ("ptb", "linux"): "2.0.101966",
    ("canary", "windows"): "2.0.102037",
    ("canary", "macos"): "2.0.102037",
    ("canary", "linux"): "2.0.102037",
    ("development", "windows"): "2.0.101991",
    ("development", "macos"): "2.0.101991",
    ("development", "linux"): "2.0.101991",
}

ELECTRON_VERSION = "44.13.2"
ELECTRON_CHROMIUM_VERSION = "152.0.7977.169"
PHOENIX_ELECTRON_VERSION = "44.12.1"
PHOENIX_CHROMIUM_VERSION = "152.0.7977.169"
DESKTOP_NATIVE_BUILD = 101988

PLATFORM_UA = {
    "windows": "Windows NT 10.0; Win64; x64",
    "macos": "Macintosh; Intel Mac OS X 10_15_7",
    "linux": "X11; Linux x86_64",
    "android": "Linux; Android 10; K",
}

DESKTOP_OS = {
    "windows": {
        "os_name": "Windows",
        "os_version": "10.0.26100",
        "os_sdk_version": "26100",
        "os_arch": "x64",
        "app_arch": "x64",
    },
    "macos": {
        "os_name": "Mac OS X",
        "os_version": "26.2.0",
        "os_sdk_version": "26",
        "os_arch": "arm64",
        "app_arch": "arm64",
    },
    "linux": {
        "os_name": "Linux",
        "os_version": "7.0.0-48.48",
        "os_sdk_version": None,
        "os_arch": "x64",
        "app_arch": "x64",
    },
}

WEB_OS = {
    "windows": ("Windows", "10"),
    "macos": ("Mac OS X", "10.15.7"),
    "linux": ("Linux", ""),
    "android": ("Android", "10"),
    "ios": ("iOS", "18.6"),
}

ISSUE_954 = "https://github.com/dolfies/discord.py-self/issues/954"
USERDOCCERS_REFERENCE = "https://docs.discord.foundation/reference"


def _web_browser_name(family: str, platform: str) -> str:
    # Mirrors Discord web client's browser detection (eh() in web.js).
    if family in ("chrome", "chromium", "vivaldi", "brave"):
        if platform == "android":
            return "Android Chrome"
        if platform == "ios":
            return "Chrome iOS"
        return "Chrome"
    if family == "edge":
        if platform == "android":
            return "Android Edge"
        if platform == "ios":
            return "Edge iOS"
        return "Edge"
    if family == "opera":
        return "Opera"
    if family == "firefox":
        if platform == "android":
            return "Android Firefox"
        if platform == "ios":
            return "Firefox iOS"
        return "Firefox"
    if family == "safari":
        return "Mobile Safari" if platform in ("ios", "android") else "Safari"
    if family == "samsung_internet":
        # Discord's detector sees Chrome in the Samsung Internet UA.
        return "Android Chrome"
    return "Chrome"


def _chromium_ua(platform: str, major: int, suffix: str = "") -> str:
    token = PLATFORM_UA.get(platform, PLATFORM_UA["windows"])
    tail = "Mobile Safari/537.36" if platform == "android" else "Safari/537.36"
    return (
        f"Mozilla/5.0 ({token}) AppleWebKit/537.36 (KHTML, like Gecko) "
        f"Chrome/{major}.0.0.0 {tail}{suffix}"
    )


def _firefox_ua(platform: str, version: str) -> str:
    major = int(version.split(".")[0])
    if platform == "android":
        return (
            f"Mozilla/5.0 (Android 10; Mobile; rv:{major}.0) "
            f"Gecko/{major}.0 Firefox/{major}.0"
        )
    tokens = {
        "windows": "Windows NT 10.0; Win64; x64",
        "macos": "Macintosh; Intel Mac OS X 10.15",
        "linux": "X11; Linux x86_64",
    }
    token = tokens.get(platform, tokens["windows"])
    return f"Mozilla/5.0 ({token}; rv:{major}.0) Gecko/20100101 Firefox/{major}.0"


def _safari_ua(platform: str, version: str, os_version: str) -> str:
    if platform == "ios":
        os_token = os_version.replace(".", "_")
        return (
            f"Mozilla/5.0 (iPhone; CPU iPhone OS {os_token} like Mac OS X) "
            "AppleWebKit/605.1.15 (KHTML, like Gecko) "
            f"Version/{version} Mobile/15E148 Safari/604.1"
        )
    return (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/605.1.15 (KHTML, like Gecko) "
        f"Version/{version} Safari/605.1.15"
    )


def _web_profile(family: str, platform: str, **overrides: Any) -> Profile:
    platform = platform.lower()
    family = family.lower()
    os_name, os_version = WEB_OS.get(platform, WEB_OS["windows"])
    browser_name = _web_browser_name(family, platform)
    browser_type = family
    accept_encoding = "gzip, deflate, br, zstd"
    hints: dict[str, str] = {}
    browser_version = ""
    major = 0
    user_agent = ""
    tls = "chrome154"

    if family in ("chrome", "brave", "vivaldi", "chromium"):
        major = (
            BRAVE_MAJOR.get(platform, 159)
            if family == "brave"
            else CHROME_MAJOR.get(platform, 160)
        )
        browser_version = f"{major}.0.0.0"
        user_agent = _chromium_ua(platform, major)
        hints = chromium_client_hints(
            browser_type=family,
            platform=platform,
            major=major,
        )
        browser_type = family
        tls = "chrome131_android" if platform == "android" else "chrome154"
    elif family == "edge":
        full = EDGE_VERSION.get(platform, "159.0.4402.72")
        major = int(full.split(".")[0])
        browser_version = f"{major}.0.0.0"
        suffix = f" EdgA/{major}.0.0.0" if platform == "android" else f" Edg/{major}.0.0.0"
        user_agent = _chromium_ua(platform, major, suffix)
        hints = chromium_client_hints(browser_type="edge", platform=platform, major=major)
        browser_type = "edge"
        tls = "chrome131_android" if platform == "android" else "chrome154"
    elif family == "opera":
        major = int(OPERA_CHROMIUM)
        opera_major = int(OPERA_VERSION.split(".")[0])
        browser_version = f"{major}.0.0.0"
        user_agent = _chromium_ua(platform, major, f" OPR/{opera_major}.0.0.0")
        hints = chromium_client_hints(
            browser_type="opera", platform=platform, major=major, brand_version=str(opera_major)
        )
        browser_type = "opera"
        tls = "chrome154"
    elif family == "samsung_internet":
        major = int(SAMSUNG_CHROMIUM)
        browser_version = f"{major}.0.0.0"
        samsung_version = SAMSUNG_INTERNET_VERSION
        user_agent = _chromium_ua(
            platform, major, f" SamsungBrowser/{samsung_version}"
        ).replace("Chrome/", "Chrome/")  # keep explicit below for clarity
        user_agent = (
            f"Mozilla/5.0 ({PLATFORM_UA['android']}) AppleWebKit/537.36 "
            f"(KHTML, like Gecko) SamsungBrowser/{samsung_version} "
            f"Chrome/{major}.0.0.0 Mobile Safari/537.36"
        )
        hints = chromium_client_hints(
            browser_type="samsung_internet",
            platform=platform,
            major=major,
            brand_version=samsung_version,
        )
        browser_type = "samsung_internet"
        tls = "chrome131_android"
    elif family == "firefox":
        browser_version = FIREFOX_VERSION
        major = int(browser_version.split(".")[0])
        user_agent = _firefox_ua(platform, browser_version)
        hints = firefox_client_hints()
        browser_type = "firefox"
        tls = "firefox160"
        accept_encoding = "gzip, deflate, br, zstd"
    elif family == "safari":
        browser_version = SAFARI_VERSION.get(platform, "26.0")
        major = int(browser_version.split(".")[0])
        user_agent = _safari_ua(platform, browser_version, os_version)
        hints = safari_client_hints()
        browser_type = "safari"
        tls = "safari270_ios" if platform == "ios" else "safari270"
        accept_encoding = "gzip, deflate, br"
    else:
        raise ValueError(f"Unsupported web browser family: {family}")

    profile = Profile(
        id=f"{family.replace('_', '-')}-{platform}",
        kind="web",
        family=family,
        platform=platform,
        channel="stable",
        browser=browser_name,
        browser_type=browser_type,
        browser_major=major,
        browser_version=browser_version,
        client_build_number=WEB_BUILD_NUMBER,
        os_name=os_name,
        os_version=os_version,
        user_agent=user_agent,
        release_channel="stable",
        default_app_state="unfocused",
        mobile=platform in ("android", "ios"),
        browser_like=True,
        uses_cookies=True,
        uses_client_hints=bool(hints),
        uses_fingerprint=True,
        uses_timezone=True,
        uses_debug_options=True,
        tls_impersonate=tls,
        accept_encoding=accept_encoding,
        client_hints=tuple(hints.items()),
        notes="Browser web client identity; XSP browser mirrors Discord's web.js detection.",
        source_urls=(ISSUE_954, USERDOCCERS_REFERENCE),
    )
    if overrides:
        profile = profile.with_overrides(**overrides)
    return profile


def _desktop_profile(
    channel: str, platform: str, *, family: str = "discord_desktop", **overrides: Any
) -> Profile:
    channel = channel.lower()
    platform = platform.lower()
    version = APP_VERSIONS.get((channel, platform), "1.0.9275")
    os_info = DESKTOP_OS.get(platform, DESKTOP_OS["windows"])
    ua = (
        f"Mozilla/5.0 ({PLATFORM_UA.get(platform, PLATFORM_UA['windows'])}) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        f"discord/{version} Chrome/{ELECTRON_CHROMIUM_VERSION} "
        f"Electron/{ELECTRON_VERSION} Safari/537.36"
    )
    hints = chromium_client_hints(
        browser_type="electron",
        platform=platform,
        major=int(ELECTRON_CHROMIUM_VERSION.split(".")[0]),
    )
    extra: tuple[tuple[str, Any], ...] = ()
    if platform == "linux":
        extra = (
            ("window_manager", "ubuntu:GNOME,ubuntu-wayland"),
            ("distro", "Ubuntu 26.04 LTS"),
            ("runtime_environment", "native"),
            ("display_server", "wayland"),
        )
    profile = Profile(
        id=f"discord-desktop-{channel}-{platform}",
        kind="desktop",
        family=family,
        platform=platform,
        channel=channel,
        browser="Discord Client",
        browser_type="electron",
        browser_major=int(ELECTRON_CHROMIUM_VERSION.split(".")[0]),
        browser_version=ELECTRON_VERSION,
        client_version=version,
        client_build_number=WEB_BUILD_NUMBER,
        native_build_number=DESKTOP_NATIVE_BUILD if platform == "windows" else None,
        os_name=os_info["os_name"],
        os_version=os_info["os_version"],
        os_version_is_release=True,
        os_sdk_version=os_info["os_sdk_version"],
        os_build_revision="4893" if platform == "windows" else "",
        os_arch=os_info["os_arch"],
        app_arch=os_info["app_arch"],
        user_agent=ua,
        release_channel=channel,
        default_app_state="focused",
        extra_properties=extra,
        capabilities=1767421,
        qos_token="CgIIAQ==",
        transport_compression=True,
        presence_afk=False,
        mobile=False,
        browser_like=True,
        uses_cookies=True,
        uses_client_hints=True,
        uses_fingerprint=True,
        uses_timezone=True,
        uses_debug_options=True,
        tls_impersonate="chrome152",
        accept_encoding="gzip, deflate, br, zstd",
        client_hints=tuple(hints.items()),
        notes="Official Discord Electron desktop app (Standard/Electron).",
        source_urls=(
            ISSUE_954,
            "https://updates.discord.com/distributions/app/manifests/latest",
            "https://cordapi.dolfi.es/api/v2/properties/",
        ),
    )
    if overrides:
        profile = profile.with_overrides(**overrides)
    return profile


def _phoenix_profile(channel: str, platform: str, **overrides: Any) -> Profile:
    channel = channel.lower()
    platform = platform.lower()
    version = PHOENIX_VERSIONS.get((channel, platform), "2.0.101989")
    os_info = DESKTOP_OS.get(platform, DESKTOP_OS["windows"])
    native = None
    try:
        native = int(version.rsplit(".", 1)[-1])
    except ValueError:
        pass
    # Verified from DiscordDevelopment.exe (Phoenix 2.0.101991):
    # UA template uses discord/<host> Chrome/152.0.7977.169 Electron/44.12.1,
    # and the binary embeds 1.0.9274 / 0.0.421 / 1.0.175 fallbacks.
    ua = (
        f"Mozilla/5.0 ({PLATFORM_UA.get(platform, PLATFORM_UA['windows'])}) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        f"discord/{version} Chrome/{PHOENIX_CHROMIUM_VERSION} "
        f"Electron/{PHOENIX_ELECTRON_VERSION} Safari/537.36"
    )
    extra: tuple[tuple[str, Any], ...] = (
        ("window_manager", "windows" if platform == "windows" else ""),
        ("distro", ""),
        ("runtime_environment", "native"),
        ("display_server", ""),
    )
    client_state_extra: tuple[tuple[str, Any], ...] = (
        ("highest_last_message_id", "0"),
        ("read_state_version", 0),
        ("user_guild_settings_version", -1),
        ("user_settings_version", -1),
        ("private_channels_version", "0"),
        ("api_code_version", 0),
    )
    profile = Profile(
        id=f"discord-phoenix-{channel}-{platform}",
        kind="desktop",
        family="discord_phoenix",
        platform=platform,
        channel=channel,
        browser="Discord Client",
        browser_type="phoenix",
        browser_major=int(PHOENIX_CHROMIUM_VERSION.split(".")[0]),
        browser_version=PHOENIX_ELECTRON_VERSION,
        client_version=version,
        client_build_number=WEB_BUILD_NUMBER,
        native_build_number=native,
        os_name=os_info["os_name"],
        os_version=os_info["os_version"],
        os_version_is_release=True,
        os_sdk_version=os_info["os_sdk_version"],
        os_build_revision="4893" if platform == "windows" else "",
        os_arch=os_info["os_arch"],
        app_arch=os_info["app_arch"],
        device="",
        device_model_name="",
        design_id="0",
        device_vendor_id="",
        install_source="standalone",
        user_agent=ua,
        release_channel=channel,
        default_app_state="focused",
        extra_properties=extra,
        gateway_client_state=client_state_extra,
        capabilities=30717,
        qos_token="CgIIAQ==",
        transport_compression=True,
        presence_afk=False,
        include_libdiscore_loaded=False,
        mobile=False,
        browser_like=True,
        uses_cookies=True,
        uses_client_hints=False,
        uses_fingerprint=True,
        uses_timezone=True,
        uses_debug_options=True,
        tls_impersonate="chrome152",
        accept_encoding="gzip, deflate, br, zstd",
        client_hints=(),
        experimental=True,
        notes=(
            "Discord Phoenix (Rust/GPUI). UA/fields verified from the downloaded "
            "Phoenix 2.0.101991 Development executable (discord/<host> Chrome/152 "
            "Electron/44.12.1, WebSuperProperties, capabilities 30717). Exact "
            "runtime host version/installation fields may require overrides."
        ),
        source_urls=(
            "https://updates.discord.com/distributions/phoenix/manifests/latest",
            "https://github.com/Clypus/phoenix-selfbot",
            ISSUE_954,
        ),
    )
    if overrides:
        profile = profile.with_overrides(**overrides)
    return profile


def android_version_code(major: int, minor: int, channel: str = "googleRelease") -> int:
    channel_digit = {
        "googleRelease": 0,
        "betaRelease": 1,
        "canaryRelease": 2,
        "developerRelease": 3,
    }.get(channel, 0)
    return int(f"{major}{channel_digit}{minor:02d}")


def _android_profile(
    *,
    profile_id: str = "discord-android",
    channel: str = "googleRelease",
    major: int = 316,
    minor: int = 11,
    device: str = "b0q",
    os_version: str = "34",
    **overrides: Any,
) -> Profile:
    build = android_version_code(major, minor, channel)
    client_version = f"{major}.{minor} - rn"
    profile = Profile(
        id=profile_id,
        kind="mobile_app",
        family="discord_android",
        platform="android",
        channel=channel,
        browser="Discord Android",
        browser_type="native_android",
        browser_major=0,
        browser_version="",
        client_version=client_version,
        client_build_number=build,
        native_build_number=None,
        os_name="Android",
        os_version=os_version,
        os_sdk_version=os_version,
        os_arch="arm64",
        app_arch="arm64",
        device=device,
        design_id=2,
        device_vendor_id="",
        user_agent=f"Discord-Android/{build};RNA",
        release_channel=channel,
        default_app_state="active",
        capabilities=161789,
        qos_token="CgA=",
        transport_compression=False,
        presence_afk=True,
        mobile=True,
        browser_like=False,
        uses_cookies=False,
        uses_client_hints=False,
        uses_fingerprint=False,
        uses_timezone=False,
        uses_debug_options=False,
        tls_impersonate="chrome131_android",
        accept_encoding="gzip, deflate",
        client_hints=(),
        notes=(
            "Discord Android app (React Native). client_build_number must equal the "
            "versionCode in Discord-Android/<build>;RNA. Pass the exact version/device "
            "from the token source if known."
        ),
        source_urls=(USERDOCCERS_REFERENCE, ISSUE_954),
    )
    if overrides:
        profile = profile.with_overrides(**overrides)
    return profile


def _ios_profile(
    *,
    profile_id: str = "discord-ios",
    client_version: str = "227.0",
    build_number: int = 58755,
    device: str = "iPhone14,5",
    os_version: str = "17.4.1",
    cfnetwork: str = "1494.0.7",
    darwin: str = "23.4.0",
    channel: str = "stable",
    **overrides: Any,
) -> Profile:
    profile = Profile(
        id=profile_id,
        kind="mobile_app",
        family="discord_ios",
        platform="ios",
        channel=channel,
        browser="Discord iOS",
        browser_type="native_ios",
        browser_major=0,
        browser_version="",
        client_version=client_version,
        client_build_number=build_number,
        native_build_number=None,
        os_name="iOS",
        os_version=os_version,
        os_sdk_version=None,
        os_arch="arm64",
        app_arch="arm64",
        device=device,
        design_id=2,
        device_vendor_id="",
        user_agent=f"Discord/{build_number} CFNetwork/{cfnetwork} Darwin/{darwin}",
        release_channel=channel,
        default_app_state="active",
        capabilities=161789,
        qos_token="CgA=",
        transport_compression=False,
        presence_afk=True,
        mobile=True,
        browser_like=False,
        uses_cookies=False,
        uses_client_hints=False,
        uses_fingerprint=False,
        uses_timezone=False,
        uses_debug_options=False,
        tls_impersonate="safari270_ios",
        accept_encoding="gzip, deflate",
        client_hints=(),
        notes=(
            "Discord iOS app. UA uses CFNetwork/Darwin form; pass the exact app "
            "version/build/device from the token source if known."
        ),
        source_urls=(USERDOCCERS_REFERENCE, ISSUE_954),
    )
    if overrides:
        profile = profile.with_overrides(**overrides)
    return profile


def _build_catalog() -> dict[str, Profile]:
    profiles: dict[str, Profile] = {}

    web_platforms = {
        "chrome": ("windows", "macos", "linux", "android"),
        "brave": ("windows", "macos", "linux", "android"),
        "edge": ("windows", "macos", "linux", "android"),
        "firefox": ("windows", "macos", "linux", "android"),
        "opera": ("windows", "macos", "linux"),
        "vivaldi": ("windows", "macos", "linux"),
        "chromium": ("windows", "macos", "linux"),
        "safari": ("macos", "ios"),
    }
    for family, platforms in web_platforms.items():
        for platform in platforms:
            p = _web_profile(family, platform)
            profiles[p.id] = p

    p = _web_profile("samsung_internet", "android")
    profiles[p.id] = p

    # Extra iOS browser aliases (WebKit-based, experimental).
    chrome_ios = _web_profile(
        "chrome",
        "ios",
        browser="Chrome iOS",
        user_agent=(
            "Mozilla/5.0 (iPhone; CPU iPhone OS 18_6 like Mac OS X) "
            "AppleWebKit/605.1.15 (KHTML, like Gecko) CriOS/160.0.0.0 "
            "Mobile/15E148 Safari/604.1"
        ),
        browser_type="safari",
        client_hints=(),
        uses_client_hints=False,
        tls_impersonate="safari270_ios",
        accept_encoding="gzip, deflate, br",
        experimental=True,
        notes="Chrome on iOS uses WebKit; token source must match this WebKit identity.",
    )
    profiles[chrome_ios.id] = chrome_ios
    firefox_ios = _web_profile(
        "firefox",
        "ios",
        browser="Firefox iOS",
        user_agent=(
            "Mozilla/5.0 (iPhone; CPU iPhone OS 18_6 like Mac OS X) "
            "AppleWebKit/605.1.15 (KHTML, like Gecko) FxiOS/162.0 "
            "Mobile/15E148 Safari/605.1.15"
        ),
        browser_type="safari",
        client_hints=(),
        uses_client_hints=False,
        tls_impersonate="safari270_ios",
        accept_encoding="gzip, deflate, br",
        experimental=True,
        notes="Firefox on iOS uses WebKit; token source must match this WebKit identity.",
    )
    profiles[firefox_ios.id] = firefox_ios

    # Discord desktop Electron channels and platforms.
    for channel in ("stable", "ptb", "canary", "development"):
        for platform in ("windows", "macos", "linux"):
            p = _desktop_profile(channel, platform)
            profiles[p.id] = p
            ph = _phoenix_profile(channel, platform)
            profiles[ph.id] = ph

    # Mobile apps.
    profiles["discord-android"] = _android_profile()
    profiles["discord-android-beta"] = _android_profile(
        profile_id="discord-android-beta", channel="betaRelease"
    )
    profiles["discord-android-canary"] = _android_profile(
        profile_id="discord-android-canary", channel="canaryRelease"
    )
    profiles["discord-android-samsung"] = _android_profile(
        profile_id="discord-android-samsung", device="b0q"
    )
    profiles["discord-ios"] = _ios_profile()
    profiles["discord-ipad"] = _ios_profile(
        profile_id="discord-ipad", device="iPad16,5", os_version="18.6"
    )
    return profiles


PROFILES: dict[str, Profile] = _build_catalog()

ALIASES: dict[str, str] = {
    "standard-windows": "discord-desktop-stable-windows",
    "standard-macos": "discord-desktop-stable-macos",
    "standard-linux": "discord-desktop-stable-linux",
    "phoenix-windows": "discord-phoenix-stable-windows",
    "phoenix-macos": "discord-phoenix-stable-macos",
    "phoenix-linux": "discord-phoenix-stable-linux",
    "canary-windows": "discord-desktop-canary-windows",
    "canary-macos": "discord-desktop-canary-macos",
    "canary-linux": "discord-desktop-canary-linux",
    "ptb-windows": "discord-desktop-ptb-windows",
    "ptb-macos": "discord-desktop-ptb-macos",
    "ptb-linux": "discord-desktop-ptb-linux",
    "development-windows": "discord-desktop-development-windows",
    "development-macos": "discord-desktop-development-macos",
    "development-linux": "discord-desktop-development-linux",
    "samsung": "samsung-internet-android",
    "android": "discord-android",
    "iphone": "discord-ios",
    "ios": "discord-ios",
    "desktop-stable": "discord-desktop-stable-windows",
    "phoenix": "discord-phoenix-stable-windows",
}


def list_profiles() -> list[Profile]:
    return list(PROFILES.values())


_CHROME_TLS_TARGETS = (
    (154, "chrome154"),
    (152, "chrome152"),
    (151, "chrome151"),
    (150, "chrome150"),
    (146, "chrome146"),
    (145, "chrome145"),
    (142, "chrome142"),
    (136, "chrome136"),
    (133, "chrome133a"),
    (131, "chrome131"),
    (124, "chrome124"),
    (123, "chrome123"),
    (120, "chrome120"),
    (119, "chrome119"),
    (116, "chrome116"),
    (110, "chrome110"),
    (107, "chrome107"),
    (104, "chrome104"),
    (101, "chrome101"),
    (100, "chrome100"),
    (99, "chrome99"),
)
_FIREFOX_TLS_TARGETS = (
    (160, "firefox160"),
    (155, "firefox155"),
    (154, "firefox154"),
    (153, "firefox153"),
    (147, "firefox147"),
    (144, "firefox144"),
    (135, "firefox135"),
    (133, "firefox133"),
)


def _closest_tls_target(
    major: int, targets: tuple[tuple[int, str], ...], default: str
) -> str:
    for min_major, target in targets:
        if major >= min_major:
            return target
    return default


def _extract_web_ua_version(profile: Profile, user_agent: str) -> Optional[str]:
    family = profile.family
    if profile.platform == "ios" and family == "chrome":
        match = re.search(r"\bCriOS/(\d+(?:\.\d+)*)", user_agent)
    elif profile.platform == "ios" and family == "firefox":
        match = re.search(r"\bFxiOS/(\d+(?:\.\d+)*)", user_agent)
    elif family in ("chrome", "brave", "vivaldi", "chromium"):
        match = re.search(r"\bChrome/(\d+(?:\.\d+)*)", user_agent)
    elif family == "edge":
        match = re.search(r"\bChrome/(\d+(?:\.\d+)*)", user_agent) or re.search(
            r"\bEdgA?/(\d+(?:\.\d+)*)", user_agent
        )
    elif family == "opera":
        match = re.search(r"\bChrome/(\d+(?:\.\d+)*)", user_agent) or re.search(
            r"\bOPR/(\d+(?:\.\d+)*)", user_agent
        )
    elif family == "samsung_internet":
        match = re.search(r"\bChrome/(\d+(?:\.\d+)*)", user_agent)
    elif family == "firefox":
        match = re.search(r"\bFirefox/(\d+(?:\.\d+)*)", user_agent)
    elif family == "safari":
        match = re.search(r"\bVersion/(\d+(?:\.\d+)*)", user_agent)
    else:
        match = None
    return match.group(1) if match else None


def _web_brand_version(profile: Profile, user_agent: str) -> Optional[str]:
    if profile.family == "opera":
        match = re.search(r"\bOPR/(\d+(?:\.\d+)*)", user_agent)
        if match:
            return str(int(match.group(1).split(".")[0]))
    if profile.family == "samsung_internet":
        match = re.search(r"\bSamsungBrowser/(\d+(?:\.\d+)*)", user_agent)
        if match:
            return match.group(1)
    return None


def _web_hints(profile: Profile, major: int, user_agent: str) -> Optional[dict[str, str]]:
    if profile.platform == "ios" and profile.family in ("chrome", "firefox"):
        return {}
    if profile.family in (
        "chrome",
        "brave",
        "edge",
        "opera",
        "vivaldi",
        "chromium",
        "samsung_internet",
    ):
        return chromium_client_hints(
            browser_type=profile.family,
            platform=profile.platform,
            major=major,
            brand_version=_web_brand_version(profile, user_agent),
        )
    if profile.family == "firefox":
        return firefox_client_hints()
    if profile.family == "safari":
        return safari_client_hints()
    return None


def _web_tls_target(profile: Profile, major: int) -> Optional[str]:
    if profile.platform == "ios":
        return "safari270_ios"
    if profile.family in ("chrome", "brave", "vivaldi", "chromium", "edge", "opera"):
        if profile.platform == "android":
            return "chrome131_android"
        return _closest_tls_target(major, _CHROME_TLS_TARGETS, "chrome99")
    if profile.family == "samsung_internet":
        return "chrome131_android"
    if profile.family == "firefox":
        return _closest_tls_target(major, _FIREFOX_TLS_TARGETS, "firefox133")
    if profile.family == "safari":
        return "safari270"
    return None


def _web_override_updates(
    profile: Profile, overrides: dict[str, Any]
) -> dict[str, Any]:
    if profile.kind != "web":
        return {}
    if not any(key in overrides for key in ("user_agent", "browser_version", "browser_major")):
        return {}
    user_agent = str(overrides.get("user_agent") or profile.user_agent)
    version = overrides.get("browser_version")
    if version is None and "user_agent" in overrides:
        version = _extract_web_ua_version(profile, user_agent)
    if "browser_major" in overrides:
        try:
            major = int(overrides["browser_major"])
        except (TypeError, ValueError):
            major = profile.browser_major
    elif version is not None:
        try:
            major = int(str(version).split(".")[0])
        except ValueError:
            major = profile.browser_major
    else:
        major = profile.browser_major
    if version is None and "browser_major" in overrides:
        version = (
            f"{major}.0"
            if profile.family in ("firefox", "safari")
            else f"{major}.0.0.0"
        )

    updates: dict[str, Any] = {}
    if major and major > 0:
        if "browser_major" not in overrides:
            updates["browser_major"] = major
        if "browser_version" not in overrides and version is not None:
            updates["browser_version"] = str(version)
        if "client_hints" not in overrides:
            hints = _web_hints(profile, major, user_agent)
            if hints is not None:
                updates["client_hints"] = tuple(hints.items())
                updates.setdefault("uses_client_hints", bool(hints))
        if "tls_impersonate" not in overrides:
            tls = _web_tls_target(profile, major)
            if tls:
                updates["tls_impersonate"] = tls
    return updates


def _desktop_override_updates(
    profile: Profile, overrides: dict[str, Any]
) -> dict[str, Any]:
    if profile.kind != "desktop" or "user_agent" not in overrides:
        return {}
    match = re.search(
        r"discord/([0-9][^\s]*) Chrome/([0-9.]+) Electron/([0-9.]+)",
        str(overrides["user_agent"] or ""),
    )
    if not match:
        return {}
    client_version = match.group(1)
    chromium_major = int(match.group(2).split(".")[0])
    updates: dict[str, Any] = {
        "client_version": client_version,
        "browser_version": match.group(3),
        "browser_major": chromium_major,
        "tls_impersonate": "chrome152",
    }
    if profile.family == "discord_phoenix":
        updates["client_hints"] = ()
        updates["uses_client_hints"] = False
        try:
            updates["native_build_number"] = int(client_version.rsplit(".", 1)[-1])
        except ValueError:
            pass
    else:
        hints = chromium_client_hints(
            browser_type="electron",
            platform=profile.platform,
            major=chromium_major,
        )
        updates["client_hints"] = tuple(hints.items())
        updates["uses_client_hints"] = bool(hints)
    return updates


def _mobile_override_updates(
    profile: Profile, overrides: dict[str, Any]
) -> dict[str, Any]:
    if profile.kind != "mobile_app" or "user_agent" not in overrides:
        return {}
    user_agent = str(overrides["user_agent"] or "")
    if profile.family == "discord_android":
        match = re.match(r"^Discord-Android/(\d+);RNA$", user_agent)
        if not match:
            return {}
        build = int(match.group(1))
        major = build // 1000
        minor = build % 100
        return {
            "client_build_number": build,
            "client_version": f"{major}.{minor} - rn",
            "tls_impersonate": "chrome131_android",
        }
    if profile.family == "discord_ios":
        match = re.match(r"^Discord/(\d+) CFNetwork/(\S+) Darwin/(\S+)$", user_agent)
        if not match:
            return {}
        return {
            "client_build_number": int(match.group(1)),
            "tls_impersonate": "safari270_ios",
        }
    return {}


def get_profile(profile_id: str, **overrides: Any) -> Profile:
    key = profile_id.strip().lower()
    key = ALIASES.get(key, key)
    try:
        profile = PROFILES[key]
    except KeyError as exc:
        available = ", ".join(sorted(PROFILES))
        raise KeyError(f"Unknown profile {profile_id!r}. Available: {available}") from exc
    if overrides:
        updates = dict(overrides)
        updates.update(_web_override_updates(profile, overrides))
        updates.update(_desktop_override_updates(profile, overrides))
        updates.update(_mobile_override_updates(profile, overrides))
        profile = profile.with_overrides(**updates)
    return profile
