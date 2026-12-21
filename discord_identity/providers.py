"""Discord property providers, environment discovery, and retry-aware HTTP.

Sources:
- cordapi.dolfi.es /api/v2/properties/* (public; used by discord.py-self)
- api.sockets.lol /discord/build, /discord/scraped, /browsers (Probabilities/Discord-Api)
- discord.com /app GLOBAL_ENV (the actual web client bootstrap data)
"""
from __future__ import annotations

import gzip
import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request
import zlib
from dataclasses import dataclass, field
from typing import Any, Mapping, Optional

from .identity import Identity

CORDAPI_BASE = "https://cordapi.dolfi.es/api/v2/properties"
SOCKETS_BASE = "https://api.sockets.lol"
DISCORD_APP_URL = "https://discord.com/app"
DISCORD_APEX_URL = "https://discord.com/api/v9/apex/experiments"

DEFAULT_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/159.0.0.0 Safari/537.36"
)

try:
    import zstandard as _zstandard
except Exception:  # pragma: no cover - optional
    _zstandard = None

URLLIB_ACCEPT_ENCODING = "gzip, deflate, zstd" if _zstandard else "gzip, deflate"


def decode_body(raw: bytes, content_encoding: str = "") -> bytes:
    """Decode gzip/deflate/zstd/br bodies returned to urllib."""
    encoding = (content_encoding or "").lower().strip()
    if not raw or not encoding or encoding == "identity":
        return raw
    try:
        if "gzip" in encoding:
            return gzip.decompress(raw)
        if "deflate" in encoding:
            try:
                return zlib.decompress(raw)
            except zlib.error:
                return zlib.decompress(raw, -zlib.MAX_WBITS)
        if "zstd" in encoding and _zstandard is not None:
            return _zstandard.ZstdDecompressor().decompress(raw)
        if "br" in encoding:
            try:
                import brotli  # type: ignore

                return brotli.decompress(raw)
            except Exception:
                try:
                    import brotlicffi  # type: ignore

                    return brotlicffi.decompress(raw)
                except Exception:
                    return raw
    except Exception:
        return raw
    return raw


def read_urllib_body(response: Any) -> bytes:
    raw = response.read()
    headers = getattr(response, "headers", None)
    encoding = ""
    if headers is not None:
        encoding = headers.get("Content-Encoding", "") or headers.get("content-encoding", "")
    return decode_body(raw, encoding)


@dataclass(frozen=True)
class DiscordEnvironment:
    """Bootstrap data from Discord's /app HTML (GLOBAL_ENV) or sockets.lol."""

    build_number: Optional[int] = None
    version_hash: str = ""
    release_channel: str = "stable"
    api_version: int = 9
    api_endpoint: str = "https://discord.com/api"
    gateway_endpoint: str = "wss://gateway.discord.gg"
    asset_endpoint: str = "https://discord.com"
    cdn_host: str = "cdn.discordapp.com"
    remote_auth_endpoint: str = "wss://remote-auth-gateway.discord.gg"
    raw: Mapping[str, Any] = field(default_factory=dict)
    source: str = ""

    def headers_for_api(self) -> dict[str, str]:
        return {"User-Agent": DEFAULT_UA}


def _retry_after_from_body(body: Any, headers: Mapping[str, str]) -> Optional[float]:
    if isinstance(body, Mapping):
        for key in ("retry_after", "retryAfter"):
            value = body.get(key)
            if isinstance(value, (int, float)):
                return max(0.0, float(value))
    for key in ("Retry-After", "retry-after"):
        value = headers.get(key) or headers.get(key.lower())
        if value:
            try:
                return max(0.0, float(value))
            except ValueError:
                pass
    return None


def _request_json_once(
    url: str,
    *,
    method: str,
    headers: Mapping[str, str],
    data: Optional[bytes],
    timeout: float,
    identity: Optional[Identity],
    backend: str,
) -> tuple[int, Any, Mapping[str, Any]]:
    use_tls = identity is not None and (backend or "").strip().lower() not in (
        "urllib",
        "none",
        "off",
    )
    if use_tls:
        from .transport import create_tls_session

        session = create_tls_session(identity, backend=backend)
        try:
            response = session.request(
                method, url, headers=headers, data=data, timeout=timeout
            )
            status = int(response.status_code)
            raw = response.content
            response_headers = response.headers
        finally:
            try:
                session.close()
            except Exception:
                pass
    else:
        req = urllib.request.Request(url, method=method, headers=headers, data=data)
        try:
            with urllib.request.urlopen(req, timeout=timeout) as response:
                status = int(
                    getattr(response, "status", 0)
                    or getattr(response, "code", 0)
                    or 200
                )
                raw = read_urllib_body(response)
                response_headers = getattr(response, "headers", None) or {}
        except urllib.error.HTTPError as exc:
            status = int(exc.code)
            raw = b""
            try:
                raw = exc.read()
            except Exception:
                pass
            response_headers = exc.headers
    try:
        body = json.loads(raw.decode("utf-8")) if raw else {}
    except Exception:
        body = None
    return status, body, response_headers or {}


def request_json(
    url: str,
    *,
    method: str = "GET",
    headers: Optional[Mapping[str, str]] = None,
    data: Optional[bytes] = None,
    timeout: float = 10.0,
    retries: int = 3,
    max_retry_wait: float = 60.0,
    sleep=time.sleep,
    identity: Optional[Identity] = None,
    backend: str = "auto",
) -> Any:
    """Fetch JSON with 429/5xx/retry_after handling (including cordapi warmup)."""
    last_error: Optional[Exception] = None
    for attempt in range(max(1, retries + 1)):
        request_headers = {
            "User-Agent": "discord-identity/1.0",
            **(dict(headers or {})),
        }
        use_tls = identity is not None and (backend or "").strip().lower() not in (
            "urllib",
            "none",
            "off",
        )
        if not use_tls and request_headers.get("Accept-Encoding"):
            request_headers["Accept-Encoding"] = URLLIB_ACCEPT_ENCODING
        try:
            status, body, response_headers = _request_json_once(
                url,
                method=method,
                headers=request_headers,
                data=data,
                timeout=timeout,
                identity=identity,
                backend=backend,
            )
        except Exception as exc:
            last_error = exc
            if attempt < retries:
                sleep(min(0.5 * (2**attempt), max_retry_wait))
                continue
            raise
        if 200 <= status < 300:
            # cordapi returns {"message": "Resource not yet loaded; try again later", "retry_after": 3.0}
            if (
                isinstance(body, Mapping)
                and body.get("retry_after") is not None
                and "properties" not in body
                and "message" in body
            ):
                wait = min(float(body.get("retry_after") or 1), max_retry_wait)
                if attempt < retries:
                    sleep(wait)
                    continue
            return body
        wait = _retry_after_from_body(body, dict(response_headers))
        retryable = status in (400, 408, 425, 429) or status >= 500
        if retryable and attempt < retries:
            if wait is None:
                wait = min(0.5 * (2**attempt), max_retry_wait)
            sleep(min(wait, max_retry_wait))
            continue
        raise RuntimeError(f"HTTP {status} for {url}: {body}")
    if last_error is not None:
        raise last_error
    raise RuntimeError(f"request failed: {url}")


def fetch_cordapi_properties(
    kind: str,
    *,
    channel: str = "stable",
    browser: Optional[str] = None,
    platform: Optional[str] = None,
    timeout: float = 10.0,
    retries: int = 3,
) -> dict[str, Any]:
    params: dict[str, str] = {"release_channel": channel}
    if browser:
        params["browser"] = browser
    if platform:
        params["platform"] = platform
    url = f"{CORDAPI_BASE}/{kind.lower()}?{urllib.parse.urlencode(params)}"
    data = request_json(
        url,
        method="POST",
        data=b"{}",
        headers={"Content-Type": "application/json"},
        timeout=timeout,
        retries=retries,
    )
    return data if isinstance(data, dict) else {}


def fetch_sockets_build(timeout: float = 10.0, retries: int = 2) -> dict[str, Any]:
    data = request_json(
        f"{SOCKETS_BASE}/discord/build", timeout=timeout, retries=retries
    )
    return data if isinstance(data, dict) else {}


def fetch_sockets_scraped(timeout: float = 10.0, retries: int = 2) -> dict[str, Any]:
    data = request_json(
        f"{SOCKETS_BASE}/discord/scraped", timeout=timeout, retries=retries
    )
    return data if isinstance(data, dict) else {}


def fetch_sockets_browsers(timeout: float = 10.0, retries: int = 2) -> dict[str, Any]:
    data = request_json(f"{SOCKETS_BASE}/browsers", timeout=timeout, retries=retries)
    return data if isinstance(data, dict) else {}


def parse_global_env(html: str) -> dict[str, Any]:
    """Extract window.GLOBAL_ENV from /app HTML (balanced-brace aware)."""
    match = re.search(r"window\.GLOBAL_ENV\s*=\s*", html)
    if not match:
        return {}
    start = match.end()
    if start >= len(html) or html[start] != "{":
        return {}
    depth = 0
    in_string = False
    escaped = False
    end = None
    for index in range(start, len(html)):
        char = html[index]
        if in_string:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == '"':
                in_string = False
            continue
        if char == '"':
            in_string = True
        elif char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
            if depth == 0:
                end = index + 1
                break
    if end is None:
        return {}
    text = html[start:end]
    text = re.sub(r"Date\.now\(\)", "0", text)
    text = re.sub(r"\bundefined\b", "null", text)
    try:
        data = json.loads(text)
    except Exception:
        return {}
    return data if isinstance(data, dict) else {}


def environment_from_env(env: Mapping[str, Any], *, source: str = "") -> DiscordEnvironment:
    build = env.get("BUILD_NUMBER") or env.get("build_number")
    try:
        build_number = int(build) if build is not None else None
    except (TypeError, ValueError):
        build_number = None
    api_version = env.get("API_VERSION") or env.get("api_version") or 9
    try:
        api_version_int = int(api_version)
    except (TypeError, ValueError):
        api_version_int = 9
    api_endpoint = str(
        env.get("API_ENDPOINT") or env.get("api_endpoint") or "//discord.com/api"
    )
    if api_endpoint.startswith("//"):
        api_endpoint = "https:" + api_endpoint
    gateway = str(
        env.get("GATEWAY_ENDPOINT")
        or env.get("gateway_endpoint")
        or "wss://gateway.discord.gg"
    )
    asset = str(
        env.get("ASSET_ENDPOINT")
        or env.get("asset_endpoint")
        or "//discord.com"
    )
    if asset.startswith("//"):
        asset = "https:" + asset
    return DiscordEnvironment(
        build_number=build_number,
        version_hash=str(
            env.get("VERSION_HASH") or env.get("version_hash") or ""
        ),
        release_channel=str(
            env.get("RELEASE_CHANNEL") or env.get("release_channel") or "stable"
        ),
        api_version=api_version_int,
        api_endpoint=api_endpoint.rstrip("/"),
        gateway_endpoint=gateway.rstrip("/"),
        asset_endpoint=asset.rstrip("/"),
        cdn_host=str(
            env.get("CDN_HOST") or env.get("cdn_host") or "cdn.discordapp.com"
        ),
        remote_auth_endpoint=str(
            env.get("REMOTE_AUTH_ENDPOINT")
            or env.get("remote_auth_endpoint")
            or "wss://remote-auth-gateway.discord.gg"
        ),
        raw=dict(env),
        source=source,
    )


def fetch_discord_environment(
    identity: Optional[Identity] = None,
    *,
    timeout: float = 15.0,
    retries: int = 2,
    use_sockets_fallback: bool = True,
    backend: str = "auto",
) -> DiscordEnvironment:
    """Read Discord's /app GLOBAL_ENV using the identity's own headers."""
    headers = (
        identity.unauthenticated_headers(include_cookies=False, json_body=False)
        if identity is not None
        else {"User-Agent": DEFAULT_UA, "Accept": "text/html"}
    )
    headers = {
        **headers,
        "Accept": "text/html,application/xhtml+xml",
    }
    html: Optional[str] = None
    use_tls = identity is not None and (backend or "").strip().lower() not in (
        "urllib",
        "none",
        "off",
    )
    if use_tls:
        try:
            from .transport import create_tls_session

            session = create_tls_session(identity, backend=backend)
            try:
                response = session.request(
                    "GET", DISCORD_APP_URL, headers=headers, timeout=timeout
                )
                if 200 <= response.status_code < 300:
                    html = response.content.decode("utf-8", errors="replace")
            finally:
                try:
                    session.close()
                except Exception:
                    pass
        except Exception:
            html = None
    if html is None:
        try:
            fallback_headers = dict(headers)
            if fallback_headers.get("Accept-Encoding"):
                fallback_headers["Accept-Encoding"] = URLLIB_ACCEPT_ENCODING
            req = urllib.request.Request(DISCORD_APP_URL, headers=fallback_headers)
            with urllib.request.urlopen(req, timeout=timeout) as response:
                html = read_urllib_body(response).decode("utf-8", errors="replace")
        except Exception:
            html = None
    if html:
        env = parse_global_env(html)
        if env:
            return environment_from_env(env, source="discord.com/app")
    if use_sockets_fallback:
        try:
            scraped = fetch_sockets_scraped(timeout=timeout, retries=retries)
            env = scraped.get("env") if isinstance(scraped, dict) else None
            if isinstance(env, dict) and env:
                return environment_from_env(env, source="api.sockets.lol/discord/scraped")
        except Exception:
            pass
    return DiscordEnvironment()


def fetch_apex_experiments(
    identity: Identity,
    *,
    surface: int = 2,
    timeout: float = 15.0,
    retries: int = 2,
    backend: str = "auto",
) -> dict[str, Any]:
    """Fetch /apex/experiments?surface=2 and persist the installation ID."""
    headers = identity.unauthenticated_headers(include_cookies=True, json_body=False)
    data = request_json(
        f"{DISCORD_APEX_URL}?surface={surface}",
        headers=headers,
        timeout=timeout,
        retries=retries,
        identity=identity,
        backend=backend,
    )
    if isinstance(data, dict):
        identity.apply_apex_experiments(data)
        return data
    return {}
