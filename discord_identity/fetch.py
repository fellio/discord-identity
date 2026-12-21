"""Public Discord/browser metadata fetchers and identity seeding."""
from __future__ import annotations

import base64
import http.cookiejar
import json
import re
import urllib.parse
import urllib.request
from dataclasses import replace
from typing import Any, Optional

from .catalog import (
    FIREFOX_VERSION,
    PHOENIX_CHROMIUM_VERSION,
    PHOENIX_ELECTRON_VERSION,
    PLATFORM_UA,
    _chromium_ua,
    _firefox_ua,
    _safari_ua,
    get_profile,
)
from .identity import Identity
from .models import Profile
from .properties import chromium_client_hints
from .transport import create_tls_session, normalize_tls_backend
from .providers import (
    fetch_apex_experiments,
    fetch_cordapi_properties,
    fetch_sockets_browsers,
    fetch_sockets_build,
)

INFO_API_BASE = "https://cordapi.dolfi.es/api/v2/properties"
UPDATES_BASE = "https://updates.discord.com/distributions"
EXPERIMENTS_URL = "https://discord.com/api/v9/experiments"
LOGIN_URL = "https://discord.com/login"

USER_AGENT = "discord-identity/1.0"


def _context_properties(location: str) -> str:
    payload = json.dumps({"location": location}, separators=(",", ":")).encode("utf-8")
    return base64.b64encode(payload).decode("ascii")


def _request(
    url: str,
    *,
    method: str = "GET",
    headers: Optional[dict[str, str]] = None,
    data: Optional[bytes] = None,
    timeout: float = 10.0,
) -> bytes:
    req = urllib.request.Request(
        url,
        method=method,
        headers={"User-Agent": USER_AGENT, **(headers or {})},
        data=data,
    )
    with urllib.request.urlopen(req, timeout=timeout) as response:
        return response.read()


def fetch_info_properties(
    kind: str,
    *,
    channel: str = "stable",
    browser: Optional[str] = None,
    platform: Optional[str] = None,
    timeout: float = 10.0,
    retries: int = 3,
) -> dict[str, Any]:
    """Fetch current Discord properties from cordapi.dolfi.es (public).

    cordapi can return a warm-up body with retry_after while it scrapes a
    variant; fetch_cordapi_properties retries that and 429/5xx responses.
    """
    return fetch_cordapi_properties(
        kind,
        channel=channel,
        browser=browser,
        platform=platform,
        timeout=timeout,
        retries=retries,
    )


def fetch_update_version(
    app: str = "app",
    *,
    channel: str = "stable",
    platform: str = "windows",
    arch: Optional[str] = None,
    timeout: float = 10.0,
) -> Optional[str]:
    """Fetch the current host_version from Discord's public update manifest."""
    platform_map = {"windows": "win", "macos": "osx", "linux": "linux"}
    plat = platform_map.get(platform.lower(), platform.lower())
    if arch is None:
        arch = "arm64" if plat == "osx" else "x64"
    url = (
        f"{UPDATES_BASE}/{app}/manifests/latest?"
        f"channel={channel.lower()}&platform={plat}&arch={arch}"
    )
    raw = _request(url, headers={"User-Agent": "Discord-Updater/1"}, timeout=timeout)
    data = json.loads(raw.decode("utf-8"))
    version = ((data.get("full") or {}).get("host_version")) if isinstance(data, dict) else None
    if isinstance(version, list) and version:
        return ".".join(str(part) for part in version[:3])
    return None


def fetch_chrome_version(platform: str = "windows", timeout: float = 10.0) -> Optional[str]:
    plat = {
        "windows": "win",
        "macos": "mac",
        "linux": "linux",
        "android": "android",
        "ios": "ios",
    }.get(platform.lower(), "win")
    url = (
        f"https://versionhistory.googleapis.com/v1/chrome/platforms/{plat}/"
        "channels/stable/versions"
    )
    raw = _request(url, timeout=timeout)
    data = json.loads(raw.decode("utf-8"))
    versions = data.get("versions") if isinstance(data, dict) else None
    if isinstance(versions, list) and versions:
        version = versions[0].get("version")
        return str(version) if version else None
    return None


def fetch_firefox_version(timeout: float = 10.0) -> Optional[str]:
    url = "https://product-details.mozilla.org/1.0/firefox_versions.json"
    raw = _request(url, timeout=timeout)
    data = json.loads(raw.decode("utf-8"))
    version = data.get("LATEST_FIREFOX_VERSION") if isinstance(data, dict) else None
    return str(version) if version else None


def fetch_edge_version(platform: str = "windows", timeout: float = 10.0) -> Optional[str]:
    url = "https://edgeupdates.microsoft.com/api/products"
    raw = _request(url, timeout=timeout)
    data = json.loads(raw.decode("utf-8"))
    platform_names = {
        "windows": {"Windows"},
        "macos": {"MacOS"},
        "linux": {"Linux"},
        "android": {"Android"},
    }.get(platform.lower(), {"Windows"})
    candidates: list[str] = []
    if isinstance(data, list):
        for product in data:
            if not isinstance(product, dict) or product.get("Product") != "Stable":
                continue
            for release in product.get("Releases") or []:
                if not isinstance(release, dict):
                    continue
                if str(release.get("Platform") or "") not in platform_names:
                    continue
                version = release.get("ProductVersion")
                if isinstance(version, str) and version:
                    candidates.append(version)
    if not candidates:
        return None
    # Sort numerically and return the newest.
    return max(candidates, key=lambda v: [int(x) for x in re.findall(r"\d+", v)] or [0])


def _browser_version_from_info(profile: Profile, data: dict[str, Any]) -> Optional[str]:
    props = data.get("properties") if isinstance(data, dict) else None
    if not isinstance(props, dict):
        return None
    if profile.family in ("chrome", "chromium", "vivaldi"):
        return str(props.get("browser_version") or "") or None
    if profile.family == "firefox":
        return str(props.get("browser_version") or "") or None
    return None


def refresh_profile(
    profile_id: str, *, timeout: float = 10.0, strict: bool = False
) -> Profile:
    """Refresh version/build fields from public APIs, with safe fallback."""
    original = get_profile(profile_id)
    try:
        if original.kind == "desktop":
            if original.family == "discord_phoenix":
                version = fetch_update_version(
                    "phoenix",
                    channel=original.channel,
                    platform=original.platform,
                    timeout=timeout,
                )
                if not version:
                    return original
                native = None
                try:
                    native = int(version.rsplit(".", 1)[-1])
                except ValueError:
                    pass
                ua = (
                    f"Mozilla/5.0 ({PLATFORM_UA.get(original.platform, PLATFORM_UA['windows'])}) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) "
                    f"discord/{version} Chrome/{PHOENIX_CHROMIUM_VERSION} "
                    f"Electron/{PHOENIX_ELECTRON_VERSION} Safari/537.36"
                )
                build = original.client_build_number
                try:
                    sockets = fetch_sockets_build(timeout=timeout)
                    if isinstance(sockets.get("build"), int):
                        build = int(sockets["build"])
                except Exception:
                    pass
                return replace(
                    original,
                    client_version=version,
                    native_build_number=native,
                    client_build_number=build,
                    user_agent=ua,
                )

            try:
                info = fetch_info_properties(
                    original.platform,
                    channel=original.channel,
                    timeout=timeout,
                )
            except Exception:
                info = {}
            props = info.get("properties") if isinstance(info, dict) else {}
            meta = info.get("metadata") if isinstance(info, dict) else {}
            props = props if isinstance(props, dict) else {}
            meta = meta if isinstance(meta, dict) else {}

            # sockets.lol tracks Stable/PTB/Canary Windows properties separately,
            # including os_build_revision and native_build_number. cordapi is
            # authoritative for cross-platform/stable data; sockets fills channel
            # specifics and Windows-only fields.
            sockets_client: Optional[dict[str, Any]] = None
            if original.platform == "windows":
                try:
                    sockets = fetch_sockets_build(timeout=timeout)
                    clients = sockets.get("clients") if isinstance(sockets, dict) else {}
                    key = {
                        "stable": "Discord",
                        "ptb": "DiscordPTB",
                        "canary": "DiscordCanary",
                    }.get(original.channel)
                    entry = clients.get(key) if isinstance(clients, dict) and key else None
                    decoded = entry.get("decoded") if isinstance(entry, dict) else None
                    if (
                        isinstance(decoded, dict)
                        and decoded.get("release_channel") == original.channel
                    ):
                        sockets_client = decoded
                except Exception:
                    sockets_client = None

            base = props
            if sockets_client and original.channel != "stable":
                base = {**props, **{k: v for k, v in sockets_client.items() if v is not None}}
            sock = sockets_client or {}

            manifest_version = fetch_update_version(
                "app",
                channel=original.channel,
                platform=original.platform,
                timeout=timeout,
            )
            client_version = manifest_version or str(
                base.get("client_version")
                or sock.get("client_version")
                or original.client_version
            )
            electron = str(
                (
                    sock.get("browser_version")
                    if original.channel != "stable" and sock.get("browser_version")
                    else None
                )
                or meta.get("electron_version")
                or base.get("browser_version")
                or sock.get("browser_version")
                or original.browser_version
            )
            chromium = ""
            if original.channel != "stable":
                match = re.search(
                    r"Chrome/([0-9.]+)",
                    str(sock.get("browser_user_agent") or ""),
                )
                if match:
                    chromium = match.group(1)
            if not chromium:
                chromium = str(meta.get("native_chrome_version") or "")
            if not chromium:
                ua_source = str(
                    base.get("browser_user_agent")
                    or sock.get("browser_user_agent")
                    or ""
                )
                match = re.search(r"Chrome/([0-9.]+)", ua_source)
                chromium = match.group(1) if match else "152.0.7977.169"
            chromium_major = int(chromium.split(".")[0])
            ua = (
                f"Mozilla/5.0 ({PLATFORM_UA.get(original.platform, PLATFORM_UA['windows'])}) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                f"discord/{client_version} Chrome/{chromium} "
                f"Electron/{electron} Safari/537.36"
            )
            hints = chromium_client_hints(
                browser_type="electron", platform=original.platform, major=chromium_major
            )
            extra_keys = (
                "window_manager",
                "distro",
                "runtime_environment",
                "display_server",
            )
            extra = tuple((k, props[k]) for k in extra_keys if k in props)
            os_release = base.get("os_version_is_release")
            if os_release is None:
                os_release = sock.get("os_version_is_release")
            if os_release is None:
                os_release = original.os_version_is_release
            return replace(
                original,
                client_version=client_version,
                browser_version=electron,
                browser_major=chromium_major,
                user_agent=ua,
                client_hints=tuple(hints.items()),
                client_build_number=int(
                    base.get("client_build_number")
                    or sock.get("client_build_number")
                    or original.client_build_number
                ),
                native_build_number=(
                    base.get("native_build_number")
                    if base.get("native_build_number") is not None
                    else (
                        sock.get("native_build_number")
                        if sock.get("native_build_number") is not None
                        else original.native_build_number
                    )
                ),
                os_name=str(base.get("os") or sock.get("os") or original.os_name),
                os_version=str(
                    base.get("os_version")
                    or sock.get("os_version")
                    or original.os_version
                ),
                os_version_is_release=os_release,
                os_build_revision=str(
                    base.get("os_build_revision")
                    or sock.get("os_build_revision")
                    or original.os_build_revision
                ),
                os_sdk_version=(
                    str(base["os_sdk_version"])
                    if base.get("os_sdk_version") is not None
                    else (
                        str(sock["os_sdk_version"])
                        if sock.get("os_sdk_version") is not None
                        else original.os_sdk_version
                    )
                ),
                os_arch=str(base.get("os_arch") or sock.get("os_arch") or original.os_arch),
                app_arch=str(
                    base.get("app_arch") or sock.get("app_arch") or original.app_arch
                ),
                extra_properties=extra,
            )

        if original.kind == "web":
            info = {}
            if original.family in ("chrome", "chromium", "vivaldi", "firefox"):
                try:
                    info = fetch_info_properties(
                        "web",
                        channel=original.channel,
                        browser="chrome" if original.family in ("chrome", "chromium", "vivaldi") else "firefox",
                        platform=original.platform,
                        timeout=timeout,
                    )
                except Exception:
                    info = {}
            props = info.get("properties") if isinstance(info, dict) else {}
            props = props if isinstance(props, dict) else {}
            try:
                sockets_versions = fetch_sockets_browsers(timeout=timeout)
            except Exception:
                sockets_versions = {}
            build = props.get("client_build_number")
            updates: dict[str, Any] = {}
            if isinstance(build, int) and build > 0:
                updates["client_build_number"] = build

            if original.family in ("chrome", "vivaldi", "chromium"):
                socket_key = "chrome_android" if original.platform == "android" else "chrome"
                socket_ver = sockets_versions.get(socket_key)
                version = (
                    fetch_chrome_version(original.platform, timeout=timeout)
                    or str(props.get("browser_version") or "")
                    or (str(socket_ver) if socket_ver else None)
                    or None
                )
                if version:
                    major = int(version.split(".")[0])
                    updates.update(
                        browser_major=major,
                        browser_version=f"{major}.0.0.0",
                        user_agent=_chromium_ua(original.platform, major),
                        client_hints=tuple(
                            chromium_client_hints(
                                browser_type=original.family,
                                platform=original.platform,
                                major=major,
                            ).items()
                        ),
                    )
            elif original.family == "edge":
                socket_ver = sockets_versions.get("edge")
                version = fetch_edge_version(original.platform, timeout=timeout) or (
                    str(socket_ver) if socket_ver else None
                )
                if version:
                    major = int(version.split(".")[0])
                    suffix = (
                        f" EdgA/{major}.0.0.0"
                        if original.platform == "android"
                        else f" Edg/{major}.0.0.0"
                    )
                    updates.update(
                        browser_major=major,
                        browser_version=f"{major}.0.0.0",
                        user_agent=_chromium_ua(original.platform, major, suffix),
                        client_hints=tuple(
                            chromium_client_hints(
                                browser_type="edge",
                                platform=original.platform,
                                major=major,
                            ).items()
                        ),
                    )
            elif original.family == "firefox":
                socket_key = "firefox_android" if original.platform == "android" else "firefox"
                socket_ver = sockets_versions.get(socket_key)
                version = (
                    fetch_firefox_version(timeout=timeout)
                    or (str(socket_ver) if socket_ver else None)
                    or FIREFOX_VERSION
                )
                if "." not in version:
                    version = version + ".0"
                major = int(version.split(".")[0])
                updates.update(
                    browser_major=major,
                    browser_version=version,
                    user_agent=_firefox_ua(original.platform, version),
                )
            elif original.family == "safari":
                socket_key = "safari_ios" if original.platform == "ios" else "safari"
                socket_ver = sockets_versions.get(socket_key)
                if socket_ver:
                    version = str(socket_ver)
                    major = int(version.split(".")[0])
                    updates.update(
                        browser_major=major,
                        browser_version=version,
                        user_agent=_safari_ua(
                            original.platform, version, original.os_version
                        ),
                    )
            return replace(original, **updates)
    except Exception:
        if strict:
            raise
        return original
    return original


def fetch_identity_seed(
    identity: Identity,
    *,
    login: bool = True,
    experiments: bool = True,
    apex: bool = True,
    timeout: float = 15.0,
    use_curl: bool = True,
    backend: str = "auto",
) -> Identity:
    """Fetch login cookies and /experiments fingerprint/installation for identity.

    Uses the identity's own headers and TLS impersonation. Never uses a token.
    """
    cookies: list[str] = []
    session = None
    if use_curl:
        try:
            session = create_tls_session(identity, backend=backend)
        except RuntimeError:
            if normalize_tls_backend(backend) != "auto":
                raise
            session = None
        except Exception:
            session = None

    try:
        if session is not None:
            if login and identity.profile.uses_cookies:
                try:
                    session.get(
                        LOGIN_URL,
                        headers=identity.unauthenticated_headers(include_cookies=False),
                        timeout=timeout,
                    )
                    cookie_dict = session.cookies.get_dict()
                    cookies.extend(f"{k}={v}" for k, v in cookie_dict.items())
                except Exception:
                    pass
            if experiments:
                headers = identity.unauthenticated_headers(
                    include_cookies=bool(cookies), json_body=False
                )
                headers["X-Context-Properties"] = _context_properties("Login")
                if identity.fingerprint:
                    headers["X-Fingerprint"] = identity.fingerprint
                response = session.get(
                    f"{EXPERIMENTS_URL}?with_guild_experiments=true",
                    headers=headers,
                    timeout=timeout,
                )
                try:
                    data = response.json()
                except Exception:
                    data = {}
                cookie_dict = session.cookies.get_dict()
                merged = {**{c.split("=", 1)[0]: c.split("=", 1)[1] for c in cookies if "=" in c}, **cookie_dict}
                identity.apply_experiments(
                    data if isinstance(data, dict) else {},
                    cookies=merged if merged else None,
                )
                if apex:
                    try:
                        fetch_apex_experiments(identity, timeout=timeout, backend=backend)
                    except Exception:
                        pass
            return identity

        # urllib fallback
        jar = http.cookiejar.CookieJar()
        opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))
        if login and identity.profile.uses_cookies:
            try:
                opener.open(
                    urllib.request.Request(
                        LOGIN_URL,
                        headers=identity.unauthenticated_headers(include_cookies=False),
                    ),
                    timeout=timeout,
                ).read()
            except Exception:
                pass
        if experiments:
            headers = identity.unauthenticated_headers(
                include_cookies=bool(jar), json_body=False
            )
            headers["X-Context-Properties"] = _context_properties("Login")
            if identity.fingerprint:
                headers["X-Fingerprint"] = identity.fingerprint
            req = urllib.request.Request(
                f"{EXPERIMENTS_URL}?with_guild_experiments=true", headers=headers
            )
            with opener.open(req, timeout=timeout) as response:
                raw = response.read()
            data = json.loads(raw.decode("utf-8")) if raw else {}
            cookie_map = {c.name: c.value for c in jar}
            identity.apply_experiments(
                data if isinstance(data, dict) else {},
                cookies=cookie_map if cookie_map else None,
            )
            if apex:
                try:
                    fetch_apex_experiments(identity, timeout=timeout, backend="urllib")
                except Exception:
                    pass
        return identity
    finally:
        if session is not None:
            try:
                session.close()
            except Exception:
                pass
