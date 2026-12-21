"""Data models for Discord client identity profiles."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Optional


def _pairs(mapping: dict[str, Any] | None) -> tuple[tuple[str, Any], ...]:
    return tuple((mapping or {}).items())


@dataclass(frozen=True)
class Profile:
    """Static description of a Discord client identity.

    A token is bound to the client identity that minted it (see
    dolfies/discord.py-self#954). A Profile describes that source client;
    Identity adds per-launch/session state on top.
    """

    id: str
    kind: str  # web | desktop | mobile_app
    family: str
    platform: str  # windows | macos | linux | android | ios
    channel: str = "stable"

    # Identity fields used in X-Super-Properties / IDENTIFY.
    browser: str = ""
    browser_type: str = "chrome"  # chrome | electron | edge | firefox | safari | opera | phoenix
    browser_major: int = 0
    browser_version: str = ""
    client_version: str = ""
    client_build_number: int = 0
    native_build_number: Optional[int] = None
    os_name: str = ""
    os_version: str = ""
    os_version_is_release: Optional[bool] = None
    os_sdk_version: Optional[str] = None
    os_build_revision: str = ""
    os_arch: str = ""
    app_arch: str = ""
    device: str = ""
    device_model_name: str = ""
    design_id: Any = None
    device_vendor_id: str = ""
    install_source: str = ""
    user_agent: str = ""
    release_channel: str = "stable"
    default_app_state: str = "unfocused"

    # Extra static properties (e.g. Linux window_manager/distro fields).
    extra_properties: tuple[tuple[str, Any], ...] = ()

    # Gateway defaults.
    extra_gateway_properties: tuple[tuple[str, Any], ...] = (
        ("is_fast_connect", False),
        ("gateway_connect_reasons", "AppSkeleton"),
    )
    gateway_client_state: tuple[tuple[str, Any], ...] = ()
    capabilities: int = 1767421
    qos_token: Optional[str] = "CgIIAQ=="
    qos_heartbeat_version: int = 32
    transport_compression: bool = True
    presence_afk: bool = False
    include_libdiscore_loaded: bool = True

    # Transport / header flags.
    mobile: bool = False
    browser_like: bool = True  # sends Origin/Referer/Sec-Fetch on REST
    uses_cookies: bool = True
    uses_client_hints: bool = True
    uses_fingerprint: bool = True
    uses_timezone: bool = True
    uses_debug_options: bool = True
    tls_impersonate: str = "chrome"
    accept_encoding: str = "gzip, deflate, br, zstd"
    client_hints: tuple[tuple[str, str], ...] = ()
    locale: str = "en-US"
    timezone: str = ""

    # Documentation / confidence metadata.
    experimental: bool = False
    notes: str = ""
    source_urls: tuple[str, ...] = ()

    def hint_dict(self) -> dict[str, str]:
        return dict(self.client_hints)

    def gateway_extra_dict(self) -> dict[str, Any]:
        return dict(self.extra_gateway_properties)

    def extra_dict(self) -> dict[str, Any]:
        return dict(self.extra_properties)

    def client_state_dict(self) -> dict[str, Any]:
        return dict(self.gateway_client_state)

    def with_overrides(self, **overrides: Any) -> "Profile":
        from dataclasses import replace

        return replace(self, **overrides)


# Backwards-friendly alias.
ProfileSpec = Profile


@dataclass(frozen=True)
class SessionSeed:
    """Optional values obtained from Discord's public auth/experiment endpoints."""

    fingerprint: str = ""
    installation_id: str = ""
    cookies: str = ""
    locale: str = ""
    timezone: str = ""


def normalize_locale(locale: Optional[str]) -> str:
    value = (locale or "en-US").strip().replace("_", "-")
    return value or "en-US"


def accept_language_for(locale: Optional[str]) -> str:
    loc = normalize_locale(locale)
    base = loc.split("-")[0].lower()
    if base == "ja":
        return "ja,en-US;q=0.9,en;q=0.8"
    if base == "en":
        return "en-US,en;q=0.9"
    return f"{loc},en-US;q=0.9,en;q=0.8"


def discord_locale_for(locale: Optional[str]) -> str:
    loc = normalize_locale(locale)
    parts = loc.split("-")
    language = parts[0].lower()
    region = parts[1].upper() if len(parts) > 1 else ""
    if language == "en":
        return "en-GB" if region == "GB" else "en-US"
    if language == "ja":
        return "ja"
    if language == "es":
        return "es-419" if region and region != "ES" else "es-ES"
    if language == "pt":
        return "pt-BR"
    if language == "zh":
        return "zh-TW" if region in ("TW", "HK", "MO", "HANT") else "zh-CN"
    if language in ("nb", "nn"):
        return "no"
    return loc or "en-US"
