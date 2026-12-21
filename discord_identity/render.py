"""Discord web client loading/render bootstrap helpers."""
from __future__ import annotations

import concurrent.futures
import re
import time
import urllib.request
import uuid
from dataclasses import dataclass, replace
from typing import Any, Optional

from .fetch import fetch_identity_seed, refresh_profile
from .identity import Identity
from .models import Profile
from .providers import (
    DiscordEnvironment,
    URLLIB_ACCEPT_ENCODING,
    decode_body,
    fetch_apex_experiments,
    fetch_discord_environment,
    parse_global_env,
    read_urllib_body,
)

APP_URL = "https://discord.com/app"
DEFAULT_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/159.0.0.0 Safari/537.36"
)

_ASSET_RE = re.compile(r'(?:src|href)="(/assets/[^"]+\.(?:js|css))"')


@dataclass(frozen=True)
class RenderMetrics:
    """Resource-loading metrics used by the app_ui_viewed science event."""

    load_id: str = ""
    total_compressed_byte_size: int = 0
    total_uncompressed_byte_size: int = 0
    total_transfer_byte_size: int = 0
    js_compressed_byte_size: int = 0
    js_uncompressed_byte_size: int = 0
    js_transfer_byte_size: int = 0
    css_compressed_byte_size: int = 0
    css_uncompressed_byte_size: int = 0
    css_transfer_byte_size: int = 0
    duration_ms_since_app_opened: int = 0
    app_hardware_acceleration_enabled: bool = True
    screen_name: str = "friends"
    asset_count: int = 0
    source: str = "measured"

    @classmethod
    def sample(cls) -> "RenderMetrics":
        """Fallback values from a real Discord web app_ui_viewed capture."""
        return cls(
            load_id=str(uuid.uuid4()),
            total_compressed_byte_size=11149616,
            total_uncompressed_byte_size=53463101,
            total_transfer_byte_size=0,
            js_compressed_byte_size=7349364,
            js_uncompressed_byte_size=36652103,
            js_transfer_byte_size=0,
            css_compressed_byte_size=667380,
            css_uncompressed_byte_size=4550726,
            css_transfer_byte_size=0,
            duration_ms_since_app_opened=2833,
            app_hardware_acceleration_enabled=True,
            screen_name="friends",
            asset_count=0,
            source="fallback-sample",
        )


def _asset_size(url: str, headers: dict[str, str], timeout: float) -> tuple[str, int, int]:
    ext = "css" if url.endswith(".css") else "js"
    try:
        req = urllib.request.Request(
            url,
            headers={
                **headers,
                "Accept": "*/*",
                "Accept-Encoding": URLLIB_ACCEPT_ENCODING,
            },
        )
        with urllib.request.urlopen(req, timeout=timeout) as response:
            raw = response.read()
            length = response.headers.get("Content-Length")
            encoding = response.headers.get("Content-Encoding", "")
            decoded = decode_body(raw, encoding)
            compressed = int(length) if length and length.isdigit() else len(raw)
            return ext, compressed, len(decoded)
    except Exception:
        return ext, 0, 0


def fetch_render_metrics(
    identity: Optional[Identity] = None,
    *,
    timeout: float = 15.0,
    fetch_assets: bool = True,
    max_assets: int = 120,
    max_workers: int = 8,
    fallback_sample: bool = True,
) -> RenderMetrics:
    """Fetch /app assets and measure the render/loading footprint.

    The real client reports js/css compressed/uncompressed/transfer sizes in
    app_ui_viewed. This measures the assets linked by the current /app HTML.
    """
    started = time.perf_counter()
    headers = (
        identity.unauthenticated_headers(include_cookies=False, json_body=False)
        if identity is not None
        else {"User-Agent": DEFAULT_UA, "Accept": "text/html"}
    )
    headers = {
        **headers,
        "Accept": "text/html,application/xhtml+xml",
        "Accept-Encoding": URLLIB_ACCEPT_ENCODING,
    }
    try:
        req = urllib.request.Request(APP_URL, headers=headers)
        with urllib.request.urlopen(req, timeout=timeout) as response:
            html = read_urllib_body(response).decode("utf-8", errors="replace")
    except Exception:
        return RenderMetrics.sample() if fallback_sample else RenderMetrics(load_id=str(uuid.uuid4()), source="unavailable")

    env = parse_global_env(html)
    asset_base = str(env.get("ASSET_ENDPOINT") or "//discord.com")
    if asset_base.startswith("//"):
        asset_base = "https:" + asset_base
    asset_base = asset_base.rstrip("/")
    js_assets: list[str] = []
    css_assets: list[str] = []
    for path in _ASSET_RE.findall(html):
        url = asset_base + path
        if url.endswith(".css"):
            if url not in css_assets:
                css_assets.append(url)
        elif url not in js_assets:
            js_assets.append(url)
    css_limit = min(len(css_assets), max(1, max_assets // 3))
    js_limit = max(1, max_assets - css_limit)
    assets = css_assets[:css_limit] + js_assets[:js_limit]

    js_compressed = js_uncompressed = css_compressed = css_uncompressed = 0
    if fetch_assets and assets:
        asset_headers = {
            "User-Agent": headers.get("User-Agent", DEFAULT_UA),
            "Accept": "*/*",
            "Accept-Language": headers.get("Accept-Language", "en-US,en;q=0.9"),
        }
        with concurrent.futures.ThreadPoolExecutor(max_workers=max_workers) as pool:
            for ext, compressed, uncompressed in pool.map(
                lambda url: _asset_size(url, asset_headers, timeout), assets
            ):
                if ext == "css":
                    css_compressed += compressed
                    css_uncompressed += uncompressed
                else:
                    js_compressed += compressed
                    js_uncompressed += uncompressed
    total_compressed = js_compressed + css_compressed
    total_uncompressed = js_uncompressed + css_uncompressed
    elapsed_ms = max(1, int((time.perf_counter() - started) * 1000))
    return RenderMetrics(
        load_id=str(uuid.uuid4()),
        total_compressed_byte_size=total_compressed,
        total_uncompressed_byte_size=total_uncompressed,
        total_transfer_byte_size=total_compressed,
        js_compressed_byte_size=js_compressed,
        js_uncompressed_byte_size=js_uncompressed,
        js_transfer_byte_size=js_compressed,
        css_compressed_byte_size=css_compressed,
        css_uncompressed_byte_size=css_uncompressed,
        css_transfer_byte_size=css_compressed,
        duration_ms_since_app_opened=elapsed_ms,
        app_hardware_acceleration_enabled=True,
        screen_name="friends",
        asset_count=len(assets),
        source="measured",
    )


@dataclass
class BootstrapResult:
    identity: Identity
    environment: DiscordEnvironment
    render_metrics: Optional[RenderMetrics]
    apex_experiments: dict[str, Any]


def _profile_from_environment(profile: Profile, env: DiscordEnvironment) -> Profile:
    updates: dict[str, Any] = {}
    if env.build_number and profile.kind in ("web", "desktop"):
        updates["client_build_number"] = env.build_number
    if profile.kind == "web" and env.release_channel:
        updates["release_channel"] = env.release_channel
    return replace(profile, **updates) if updates else profile


def bootstrap_identity(
    profile: Profile | str,
    *,
    refresh: bool = True,
    fetch_env: bool = True,
    seed: bool = True,
    apex: bool = True,
    render_metrics: bool = True,
    timeout: float = 15.0,
    use_curl: bool = True,
    tls_backend: str = "auto",
    locale: Optional[str] = None,
    timezone: Optional[str] = None,
    app_state: Optional[str] = None,
    cookies: Any = None,
    fingerprint: Optional[str] = None,
    installation_id: Optional[str] = None,
) -> BootstrapResult:
    """Replicate the web/desktop client bootstrap: env -> cookies/fingerprint -> apex."""
    if isinstance(profile, str):
        resolved = refresh_profile(profile, timeout=timeout) if refresh else None
        if resolved is None:
            from .catalog import get_profile

            resolved = get_profile(profile)
        profile_obj = resolved
    else:
        profile_obj = profile

    identity = Identity(
        profile_obj,
        locale=locale,
        timezone=timezone,
        app_state=app_state,
        cookies=cookies,
        fingerprint=fingerprint,
        installation_id=installation_id,
    )

    env = DiscordEnvironment()
    if fetch_env:
        try:
            env = fetch_discord_environment(identity, timeout=timeout, backend=tls_backend)
        except Exception:
            env = DiscordEnvironment()
        if env.build_number or env.release_channel:
            identity.profile = _profile_from_environment(identity.profile, env)

    if seed:
        try:
            fetch_identity_seed(
                identity,
                login=True,
                experiments=True,
                apex=False,
                timeout=timeout,
                use_curl=use_curl,
                backend=tls_backend,
            )
        except Exception:
            pass
    apex_data: dict[str, Any] = {}
    if apex:
        try:
            apex_data = fetch_apex_experiments(identity, timeout=timeout, backend=tls_backend)
        except Exception:
            apex_data = {}
    if identity.installation_id:
        apex_data.setdefault("installation", identity.installation_id)

    metrics = None
    if render_metrics and identity.profile.family != "discord_phoenix":
        try:
            metrics = fetch_render_metrics(identity, timeout=timeout)
        except Exception:
            metrics = None
    return BootstrapResult(
        identity=identity,
        environment=env,
        render_metrics=metrics,
        apex_experiments=apex_data,
    )
