"""X-Super-Properties, client hints, launch signatures and related helpers."""
from __future__ import annotations

import base64
import json
import random
import time
import uuid
from typing import Any, Optional

from .models import Profile, normalize_locale

# libdiscore client-mod detection bits (see Discord Userdoccers / dpy-self).
CLIENT_MOD_BITS = 0b00000000100000000001000000010000000010000001000000001000000000000010000010000001000000000100000000000001000000000000100000000000

_CHROMIUM_GREASE_CHARS = (" ", "(", ":", "-", ".", "/", ")", ";", "=", "?", "_")
_CHROMIUM_GREASE_VERSIONS = ("8", "99", "24")
_CHROMIUM_ORDERS = {
    2: ((0, 1), (1, 0)),
    3: (
        (0, 1, 2),
        (0, 2, 1),
        (1, 0, 2),
        (1, 2, 0),
        (2, 0, 1),
        (2, 1, 0),
    ),
}


def generate_launch_signature() -> str:
    """UUIDv4 with the 12 client-mod bits cleared."""
    value = uuid.uuid4().int & (~CLIENT_MOD_BITS & ((1 << 128) - 1))
    return str(uuid.UUID(int=value))


def generate_mobile_launch_signature() -> str:
    """Mobile clients use a numeric nanosecond-style launch signature."""
    return str(time.time_ns())


def chromium_brand_versions(
    major: int, brand: Optional[str], brand_version: Optional[str] = None
) -> list[tuple[str, str]]:
    """Chromium GREASE brand list in Chromium's deterministic order."""
    seed = int(major)
    grease = (
        f"Not{_CHROMIUM_GREASE_CHARS[seed % len(_CHROMIUM_GREASE_CHARS)]}"
        f"A{_CHROMIUM_GREASE_CHARS[(seed + 1) % len(_CHROMIUM_GREASE_CHARS)]}Brand"
    )
    grease_version = _CHROMIUM_GREASE_VERSIONS[seed % len(_CHROMIUM_GREASE_VERSIONS)]
    brands: list[tuple[str, str]] = [(grease, grease_version), ("Chromium", str(major))]
    if brand:
        brands.append((brand, str(brand_version or major)))
    order = _CHROMIUM_ORDERS[len(brands)][seed % len(_CHROMIUM_ORDERS[len(brands)])]
    shuffled: list[tuple[str, str]] = [("", "")] * len(brands)
    for i, pos in enumerate(order):
        shuffled[pos] = brands[i]
    return shuffled


def sec_ch_ua(major: int, brand: Optional[str], brand_version: Optional[str] = None) -> str:
    return ", ".join(
        f'"{name}";v="{version}"'
        for name, version in chromium_brand_versions(major, brand, brand_version)
    )


def chromium_client_hints(
    *,
    browser_type: str,
    platform: str,
    major: int,
    brand_version: Optional[str] = None,
) -> dict[str, str]:
    brand = {
        "chrome": "Google Chrome",
        "brave": "Brave",
        "edge": "Microsoft Edge",
        "opera": "Opera",
        "samsung_internet": "Samsung Internet",
        "vivaldi": "Google Chrome",
        "chromium": None,
        "electron": None,
        "phoenix": None,
    }.get(browser_type, "Google Chrome")
    platform_label = {
        "windows": "Windows",
        "macos": "macOS",
        "linux": "Linux",
        "android": "Android",
        "ios": "iOS",
    }.get(platform, platform)
    return {
        "Priority": "u=0, i",
        "Sec-CH-UA": sec_ch_ua(major, brand, brand_version),
        "Sec-CH-UA-Mobile": "?1" if platform in ("android", "ios") else "?0",
        "Sec-CH-UA-Platform": f'"{platform_label}"',
    }


def firefox_client_hints() -> dict[str, str]:
    return {"Alt-Used": "discord.com", "TE": "trailers"}


def safari_client_hints() -> dict[str, str]:
    return {"Priority": "u=3, i"}


def build_super_properties(
    profile: Profile,
    *,
    launch_id: str,
    launch_signature: str,
    heartbeat_session_id: str,
    app_state: str,
    device_vendor_id: str = "",
    locale: Optional[str] = None,
) -> dict[str, Any]:
    loc = normalize_locale(locale or profile.locale)

    if profile.kind == "web":
        props: dict[str, Any] = {
            "os": profile.os_name,
            "browser": profile.browser,
            "device": profile.device or "",
            "system_locale": loc,
            "has_client_mods": False,
            "browser_user_agent": profile.user_agent,
            "browser_version": profile.browser_version,
            "os_version": profile.os_version,
            "referrer": "",
            "referring_domain": "",
            "referrer_current": "",
            "referring_domain_current": "",
            "release_channel": profile.release_channel,
            "client_build_number": profile.client_build_number,
            "client_event_source": None,
            "client_launch_id": launch_id,
            "launch_signature": launch_signature,
            "client_heartbeat_session_id": heartbeat_session_id,
            "client_app_state": app_state,
        }
    elif profile.kind == "desktop":
        if profile.family == "discord_phoenix":
            # Verified from Phoenix DiscordDevelopment.exe WebSuperProperties field list.
            props = {
                "os": profile.os_name,
                "browser": profile.browser or "Discord Client",
                "device": profile.device,
                "device_model_name": profile.device_model_name,
                "system_locale": loc,
                "has_client_mods": False,
                "client_version": profile.client_version,
                "release_channel": profile.release_channel,
                "device_vendor_id": profile.device_vendor_id,
                "design_id": profile.design_id if profile.design_id is not None else 0,
                "browser_user_agent": profile.user_agent,
                "browser_version": profile.browser_version,
                "os_version": profile.os_version,
                "os_version_is_release": (
                    profile.os_version_is_release
                    if profile.os_version_is_release is not None
                    else True
                ),
                "os_sdk_version": (
                    str(profile.os_sdk_version)
                    if profile.os_sdk_version is not None
                    else ""
                ),
                "client_build_number": profile.client_build_number,
                "client_event_source": None,
                "client_launch_id": launch_id,
                "install_source": profile.install_source or "standalone",
                "launch_signature": launch_signature,
                "client_heartbeat_session_id": heartbeat_session_id,
                "client_app_state": app_state,
                "os_arch": profile.os_arch,
                "app_arch": profile.app_arch,
                "window_manager": profile.extra_dict().get("window_manager", ""),
                "distro": profile.extra_dict().get("distro", ""),
                "runtime_environment": profile.extra_dict().get(
                    "runtime_environment", "native"
                ),
                "display_server": profile.extra_dict().get("display_server", ""),
                "os_build_revision": profile.os_build_revision,
                "native_build_number": (
                    profile.native_build_number
                    if profile.native_build_number is not None
                    else profile.client_build_number
                ),
            }
        else:
            props = {
                "os": profile.os_name,
                "browser": profile.browser or "Discord Client",
                "release_channel": profile.release_channel,
                "client_version": profile.client_version,
                "os_version": profile.os_version,
                "os_arch": profile.os_arch,
                "app_arch": profile.app_arch,
                "system_locale": loc,
                "has_client_mods": False,
                "client_launch_id": launch_id,
                "browser_user_agent": profile.user_agent,
                "browser_version": profile.browser_version,
            }
            if profile.os_version_is_release is not None:
                props["os_version_is_release"] = profile.os_version_is_release
            if profile.os_sdk_version is not None:
                props["os_sdk_version"] = str(profile.os_sdk_version)
            if profile.os_build_revision:
                props["os_build_revision"] = profile.os_build_revision
            props["client_build_number"] = profile.client_build_number
            if profile.native_build_number is not None:
                props["native_build_number"] = profile.native_build_number
            props["client_event_source"] = None
            props["launch_signature"] = launch_signature
            props["client_heartbeat_session_id"] = heartbeat_session_id
            props["client_app_state"] = app_state
    elif profile.kind == "mobile_app":
        props = {
            "os": profile.os_name,
            "browser": profile.browser,
            "device": profile.device,
            "system_locale": loc,
            "has_client_mods": False,
            "client_version": profile.client_version,
            "release_channel": profile.release_channel,
            "device_vendor_id": device_vendor_id,
            "design_id": profile.design_id if profile.design_id is not None else 2,
            "browser_user_agent": "",
            "browser_version": "",
            "os_version": profile.os_version,
        }
        if profile.os_sdk_version is not None:
            props["os_sdk_version"] = str(profile.os_sdk_version)
        props.update(
            {
                "client_build_number": profile.client_build_number,
                "client_event_source": None,
                "client_launch_id": launch_id,
                "launch_signature": launch_signature,
                "client_heartbeat_session_id": heartbeat_session_id,
                "client_app_state": app_state,
            }
        )
    else:
        raise ValueError(f"Unknown profile kind: {profile.kind}")

    for key, value in profile.extra_properties:
        props[key] = value
    return props


def encode_super_properties(props: dict[str, Any]) -> str:
    raw = json.dumps(props, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    return base64.b64encode(raw).decode("ascii")


def compact_json(data: Any) -> str:
    return json.dumps(data, separators=(",", ":"), ensure_ascii=False)
