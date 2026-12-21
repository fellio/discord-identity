"""Optional TLS/HTTP impersonation transports matching the identity's profile."""
from __future__ import annotations

import datetime as _dt
import http.cookiejar
import importlib.util
import json as _json
import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from typing import Any, Optional

from .identity import Identity
from .models import Profile

TLS_BACKENDS = (
    "curl_cffi",
    "impit",
    "primp",
    "rnet",
    "wreq",
    "tls_client",
)

DEFAULT_BACKEND_PRIORITY = (
    "impit",
    "curl_cffi",
    "wreq",
    "primp",
    "rnet",
    "tls_client",
)

_BACKEND_MODULES = {
    "curl_cffi": "curl_cffi",
    "impit": "impit",
    "primp": "primp",
    "rnet": "rnet",
    "wreq": "wreq",
    "tls_client": "tls_client",
}

_INSTALL_HINTS = {
    "curl_cffi": "curl_cffi>=0.17",
    "impit": "impit>=0.15.4",
    "primp": "primp>=2.0.2",
    "rnet": "rnet>=2.4.2",
    "wreq": "wreq>=0.13.1",
    "tls_client": "tls-client>=2.0.0",
}

# Profile names exposed by the pinned minimum versions.  The mapping picks
# the nearest available target when an exact version is unavailable.
_IMPIT_CHROME = [100, 101, 104, 107, 110, 116, 124, 125, 131, 136, 142, 151, 155, 156, 157]
_IMPIT_FIREFOX = [128, 133, 135, 144, 158]

_PRIMP_CHROME = list(range(144, 159))
_PRIMP_EDGE = list(range(144, 159))
_PRIMP_FIREFOX = [140, 146, 147, 148, 149, 150, 151, 153]
_PRIMP_OPERA = list(range(126, 142))
_PRIMP_SAFARI = ["18.5", "26", "26.3", "26.4"]

_WREQ_CHROME = [
    100, 101, 104, 105, 106, 107, 108, 109, 110, 114, 116, 117, 118, 119,
    120, 123, 124, 126, 127, 128, 129, 130, 131, 132, 133, 134, 135, 136,
    137, 138, 139, 140, 141, 142, 143, 144, 145, 146, 147, 148, 149, 150,
    151, 152, 153, 154,
]
_WREQ_EDGE = [101, 122, 127, 131, 134, 135, 136, 137, 138, 139, 140, 141, 142, 143, 144, 145, 146, 147, 148]
_WREQ_FIREFOX = [109, 117, 128, 133, 135, 136, 139, 142, 143, 144, 145, 146, 147, 148, 149, 150, 151, 152]
_WREQ_OPERA = list(range(116, 132))

_RNET_CHROME = [
    100, 101, 104, 105, 106, 107, 108, 109, 110, 114, 116, 117, 118, 119,
    120, 123, 124, 126, 127, 128, 129, 130, 131, 132, 133, 134, 135, 136,
    137,
]
_RNET_EDGE = [101, 122, 127, 131, 134]
_RNET_FIREFOX = [109, 117, 128, 133, 135, 136, 139]
_RNET_OPERA = [116, 117]

_TLS_CLIENT_CHROME = [
    103, 104, 105, 106, 107, 108, 109, 110, 111, 112, 116, 117, 120, 124,
    131, 133, 144, 146, 150, 152,
]
_TLS_CLIENT_FIREFOX = [102, 104, 105, 106, 108, 110, 117, 120, 123, 132, 133, 135, 147, 148]


def _header_text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, bytes):
        return value.decode("latin-1")
    if isinstance(value, memoryview):
        return bytes(value).decode("latin-1")
    return str(value)


class ResponseHeaders(Mapping[str, str]):
    """Case-insensitive response headers preserving repeated Set-Cookie values."""

    def __init__(self, pairs: Iterable[tuple[Any, Any]] = ()) -> None:
        self._pairs = [(_header_text(k), _header_text(v)) for k, v in pairs]
        self._first: dict[str, str] = {}
        for key, value in self._pairs:
            self._first.setdefault(key.lower(), value)

    def get_list(self, name: str) -> list[str]:
        lower = name.lower()
        return [value for key, value in self._pairs if key.lower() == lower]

    def get_all(self, name: str) -> list[str]:
        return self.get_list(name)

    def multi_items(self) -> list[tuple[str, str]]:
        return list(self._pairs)

    def get(self, key: str, default: Any = None) -> Any:
        return self._first.get(str(key).lower(), default)

    def __getitem__(self, key: str) -> str:
        lower = str(key).lower()
        if lower not in self._first:
            raise KeyError(key)
        return self._first[lower]

    def __iter__(self):
        return iter(self._first)

    def __len__(self) -> int:
        return len(self._first)

    def items(self) -> list[tuple[str, str]]:
        return list(self._first.items())


class CookieStore:
    """Small requests-like cookie store backed by a name -> value dict."""

    def __init__(self) -> None:
        self._cookies: dict[str, str] = {}

    def update(self, cookies: Any = None) -> None:
        if not cookies:
            return
        if isinstance(cookies, Mapping):
            for key, value in cookies.items():
                self._cookies[str(key)] = str(value)
            return
        for item in cookies:
            if isinstance(item, (tuple, list)) and len(item) == 2:
                self._cookies[str(item[0])] = str(item[1])
            else:
                name = getattr(item, "name", None)
                value = getattr(item, "value", None)
                if name is not None and value is not None:
                    self._cookies[str(name)] = str(value)

    def update_from_headers(self, headers: Mapping[str, Any]) -> None:
        get_list = getattr(headers, "get_list", None)
        values = get_list("set-cookie") if callable(get_list) else []
        for raw in values:
            first = str(raw).split(";", 1)[0].strip()
            if "=" in first:
                key, value = first.split("=", 1)
                self._cookies[key.strip()] = value.strip()

    def get_dict(self) -> dict[str, str]:
        return dict(self._cookies)


@dataclass
class TLSResponse:
    status_code: int
    headers: ResponseHeaders
    content: bytes
    url: str = ""
    cookies: dict[str, str] = field(default_factory=dict)

    @property
    def text(self) -> str:
        return self.content.decode("utf-8", errors="replace")

    def json(self) -> Any:
        return _json.loads(self.content.decode("utf-8"))


@dataclass(frozen=True)
class TLSBackendTarget:
    target: str
    options: Mapping[str, Any] = field(default_factory=dict)


def normalize_tls_backend(name: str) -> str:
    value = (name or "").strip().lower().replace("-", "_")
    aliases = {
        "auto": "auto",
        "curl": "curl_cffi",
        "curl_cffi": "curl_cffi",
        "impit": "impit",
        "primp": "primp",
        "rnet": "rnet",
        "wreq": "wreq",
        "tls_client": "tls_client",
    }
    if value not in aliases:
        raise ValueError(
            f"Unknown TLS backend {name!r}. Choose from: auto, {', '.join(TLS_BACKENDS)}"
        )
    return aliases[value]


def _backend_available(backend: str) -> bool:
    module = _BACKEND_MODULES.get(backend)
    if not module:
        return False
    try:
        return importlib.util.find_spec(module) is not None
    except Exception:
        return False


def tls_backend_available(backend: str) -> bool:
    return _backend_available(normalize_tls_backend(backend))


def list_tls_backends() -> dict[str, bool]:
    return {name: _backend_available(name) for name in TLS_BACKENDS}


def _parse_tls_target(profile: Profile) -> tuple[str, int, bool]:
    raw = (profile.tls_impersonate or "").strip().lower()
    match = re.match(r"chrome(\d+)(_android)?$", raw)
    if match:
        return "chrome", int(match.group(1)), bool(match.group(2))
    match = re.match(r"firefox(\d+)$", raw)
    if match:
        return "firefox", int(match.group(1)), False
    match = re.match(r"safari(\d+)(_ios)?$", raw)
    if match:
        return ("safari_ios" if match.group(2) else "safari"), int(match.group(1)), bool(match.group(2))
    return "unknown", 0, False


def _nearest(version: int, available: list[int]) -> int:
    return min(available, key=lambda value: (abs(value - version), -value))


def _safari_version_number(raw: int) -> float:
    if raw >= 100:
        return float(f"{raw // 10}.{raw % 10}")
    return float(raw)


def _nearest_safari(version: int, available: list[str]) -> str:
    wanted = _safari_version_number(version)
    return min(available, key=lambda value: (abs(float(value) - wanted), -float(value)))


def _impit_target(profile: Profile, *, strict: bool = False) -> Optional[TLSBackendTarget]:
    family, version, android = _parse_tls_target(profile)
    if family == "chrome":
        if android:
            if strict:
                return None
            return TLSBackendTarget(f"chrome{_nearest(version, _IMPIT_CHROME)}")
        return TLSBackendTarget(f"chrome{_nearest(version, _IMPIT_CHROME)}")
    if family == "firefox":
        if strict and profile.platform == "android":
            return None
        return TLSBackendTarget(f"firefox{_nearest(version, _IMPIT_FIREFOX)}")
    if family == "safari_ios":
        if strict and profile.kind != "web":
            return None
        return TLSBackendTarget("ios18")
    return None


def _primp_target(profile: Profile) -> Optional[TLSBackendTarget]:
    family, version, _ = _parse_tls_target(profile)
    os_name = {
        "windows": "windows",
        "macos": "macos",
        "linux": "linux",
        "android": "android",
        "ios": "ios",
    }.get(profile.platform)
    if family == "chrome":
        if profile.family == "edge":
            target = f"edge_{_nearest(version, _PRIMP_EDGE)}"
        elif profile.family == "opera":
            target = f"opera_{_nearest(version, _PRIMP_OPERA)}"
        else:
            target = f"chrome_{_nearest(version, _PRIMP_CHROME)}"
    elif family == "firefox":
        target = f"firefox_{_nearest(version, _PRIMP_FIREFOX)}"
    elif family in ("safari", "safari_ios"):
        target = f"safari_{_nearest_safari(version, _PRIMP_SAFARI)}"
        if family == "safari_ios":
            os_name = "ios"
    else:
        return None
    return TLSBackendTarget(target, {"impersonate_os": os_name} if os_name else {})


def _wreq_target(profile: Profile) -> Optional[TLSBackendTarget]:
    family, version, _ = _parse_tls_target(profile)
    if family == "chrome":
        if profile.family == "edge":
            return TLSBackendTarget(f"Edge{_nearest(version, _WREQ_EDGE)}")
        if profile.family == "opera":
            return TLSBackendTarget(f"Opera{_nearest(version, _WREQ_OPERA)}")
        if profile.kind == "mobile_app" and profile.platform == "android":
            return TLSBackendTarget("OkHttp5")
        return TLSBackendTarget(f"Chrome{_nearest(version, _WREQ_CHROME)}")
    if family == "firefox":
        if profile.kind == "mobile_app" and profile.platform == "android":
            return TLSBackendTarget("OkHttp5")
        return TLSBackendTarget(f"Firefox{_nearest(version, _WREQ_FIREFOX)}")
    if family == "safari_ios":
        return TLSBackendTarget("SafariIos26_2")
    if family == "safari":
        return TLSBackendTarget("Safari26_4")
    return None


def _rnet_target(profile: Profile) -> Optional[TLSBackendTarget]:
    family, version, _ = _parse_tls_target(profile)
    if family == "chrome":
        if profile.family == "edge":
            return TLSBackendTarget(f"Edge{_nearest(version, _RNET_EDGE)}")
        if profile.family == "opera":
            return TLSBackendTarget(f"Opera{_nearest(version, _RNET_OPERA)}")
        if profile.kind == "mobile_app" and profile.platform == "android":
            return TLSBackendTarget("OkHttp5")
        return TLSBackendTarget(f"Chrome{_nearest(version, _RNET_CHROME)}")
    if family == "firefox":
        if profile.kind == "mobile_app" and profile.platform == "android":
            return TLSBackendTarget("OkHttp5")
        return TLSBackendTarget(f"Firefox{_nearest(version, _RNET_FIREFOX)}")
    if family == "safari_ios":
        return TLSBackendTarget("SafariIos18_1_1")
    if family == "safari":
        return TLSBackendTarget("Safari18_5")
    return None


def _tls_client_target(profile: Profile) -> Optional[TLSBackendTarget]:
    family, version, _ = _parse_tls_target(profile)
    if family == "chrome":
        if profile.family == "brave":
            return TLSBackendTarget("brave_146")
        if profile.family == "opera":
            return TLSBackendTarget("opera_91")
        if profile.kind == "mobile_app" and profile.platform == "android":
            return TLSBackendTarget("okhttp4_android_13")
        return TLSBackendTarget(f"chrome_{_nearest(version, _TLS_CLIENT_CHROME)}")
    if family == "firefox":
        if profile.kind == "mobile_app" and profile.platform == "android":
            return TLSBackendTarget("okhttp4_android_13")
        return TLSBackendTarget(f"firefox_{_nearest(version, _TLS_CLIENT_FIREFOX)}")
    if family == "safari_ios":
        return TLSBackendTarget("safari_ios_26_0")
    if family == "safari":
        return TLSBackendTarget("safari_16_0")
    return None


def tls_target_for_backend(
    profile: Profile,
    backend: str,
    *,
    strict: bool = False,
) -> Optional[TLSBackendTarget]:
    """Map a profile's TLS target to a backend-specific impersonation target."""
    name = normalize_tls_backend(backend)
    if name == "auto":
        raise ValueError("backend='auto' cannot be mapped directly")
    if name == "curl_cffi":
        target = (profile.tls_impersonate or "").strip()
        return TLSBackendTarget(target) if target else None
    if name == "impit":
        return _impit_target(profile, strict=strict)
    if name == "primp":
        return _primp_target(profile)
    if name == "rnet":
        return _rnet_target(profile)
    if name == "wreq":
        return _wreq_target(profile)
    if name == "tls_client":
        return _tls_client_target(profile)
    return None


def resolve_tls_backend(identity: Identity, backend: str = "auto") -> str:
    name = normalize_tls_backend(backend)
    if name != "auto":
        if not _backend_available(name):
            hint = _INSTALL_HINTS[name]
            raise RuntimeError(
                f"TLS backend {name!r} is not installed. Install it with: pip install '{hint}'"
            )
        return name
    for candidate in DEFAULT_BACKEND_PRIORITY:
        if not _backend_available(candidate):
            continue
        if tls_target_for_backend(identity.profile, candidate, strict=True) is not None:
            return candidate
    for candidate in DEFAULT_BACKEND_PRIORITY:
        if not _backend_available(candidate):
            continue
        if tls_target_for_backend(identity.profile, candidate, strict=False) is not None:
            return candidate
    raise RuntimeError(
        "No TLS impersonation backend is installed. "
        "Install with: pip install 'discord-identity[tls]'"
    )


class _ImpitAdapter:
    backend = "impit"

    def __init__(
        self,
        identity: Identity,
        target: TLSBackendTarget,
        *,
        proxy: Optional[str] = None,
        timeout: Optional[float] = None,
        **kwargs: Any,
    ) -> None:
        import impit

        jar = kwargs.pop("cookie_jar", None)
        self._jar = jar if jar is not None else http.cookiejar.CookieJar()
        options: dict[str, Any] = {
            "browser": target.target,
            "cookie_jar": self._jar,
            "follow_redirects": True,
        }
        options.update(target.options)
        if proxy:
            options["proxy"] = proxy
        if timeout is not None:
            options["timeout"] = timeout
        options.update(kwargs)
        self._client = impit.Client(**options)

    def request(
        self,
        method: str,
        url: str,
        *,
        headers: Optional[Mapping[str, str]] = None,
        body: Optional[bytes] = None,
        timeout: Optional[float] = None,
    ) -> TLSResponse:
        kwargs: dict[str, Any] = {}
        if headers is not None:
            kwargs["headers"] = dict(headers)
        if body is not None:
            kwargs["content"] = body
        if timeout is not None:
            kwargs["timeout"] = timeout
        response = self._client.request(method.upper(), url, **kwargs)
        header_obj = response.headers
        if hasattr(header_obj, "multi_items"):
            pairs = list(header_obj.multi_items())
        elif hasattr(header_obj, "items"):
            pairs = list(header_obj.items())
        else:
            pairs = []
        cookies = {cookie.name: cookie.value for cookie in self._jar}
        return TLSResponse(
            int(response.status_code),
            ResponseHeaders(pairs),
            bytes(response.content),
            str(getattr(response, "url", "") or url),
            cookies,
        )

    def close(self) -> None:
        close = getattr(self._client, "close", None)
        if callable(close):
            close()


class _PrimpAdapter:
    backend = "primp"

    def __init__(
        self,
        identity: Identity,
        target: TLSBackendTarget,
        *,
        proxy: Optional[str] = None,
        timeout: Optional[float] = None,
        **kwargs: Any,
    ) -> None:
        import primp

        options: dict[str, Any] = {"impersonate": target.target}
        options.update(target.options)
        if proxy:
            options["proxy"] = proxy
        if timeout is not None:
            options["timeout"] = timeout
        options.update(kwargs)
        self._client = primp.Client(**options)

    def request(
        self,
        method: str,
        url: str,
        *,
        headers: Optional[Mapping[str, str]] = None,
        body: Optional[bytes] = None,
        timeout: Optional[float] = None,
    ) -> TLSResponse:
        kwargs: dict[str, Any] = {}
        if headers is not None:
            kwargs["headers"] = dict(headers)
        if body is not None:
            kwargs["content"] = body
        if timeout is not None:
            kwargs["timeout"] = timeout
        response = self._client.request(method.upper(), url, **kwargs)
        pairs = list(response.headers.items()) if hasattr(response.headers, "items") else []
        cookies: dict[str, str] = {}
        try:
            response_url = str(getattr(response, "url", "") or url)
            cookies.update(self._client.get_cookies(response_url) or {})
        except Exception:
            pass
        try:
            cookies.update(response.cookies or {})
        except Exception:
            pass
        return TLSResponse(
            int(response.status_code),
            ResponseHeaders(pairs),
            bytes(response.content),
            str(getattr(response, "url", "") or url),
            cookies,
        )

    def close(self) -> None:
        close = getattr(self._client, "close", None)
        if callable(close):
            close()


class _RnetAdapter:
    backend = "rnet"

    def __init__(
        self,
        identity: Identity,
        target: TLSBackendTarget,
        *,
        proxy: Optional[str] = None,
        timeout: Optional[float] = None,
        **kwargs: Any,
    ) -> None:
        import rnet

        self._mod = rnet
        options: dict[str, Any] = {
            "impersonate": getattr(rnet.Impersonate, target.target),
            "cookie_store": True,
        }
        options.update(target.options)
        if proxy:
            options["proxies"] = [rnet.Proxy.all(proxy)]
        if timeout is not None:
            options["timeout"] = timeout
        options.update(kwargs)
        self._client = rnet.BlockingClient(**options)

    def request(
        self,
        method: str,
        url: str,
        *,
        headers: Optional[Mapping[str, str]] = None,
        body: Optional[bytes] = None,
        timeout: Optional[float] = None,
    ) -> TLSResponse:
        kwargs: dict[str, Any] = {}
        if headers is not None:
            kwargs["headers"] = dict(headers)
        if body is not None:
            kwargs["body"] = body
        if timeout is not None:
            kwargs["timeout"] = timeout
        response = self._client.request(
            getattr(self._mod.Method, method.upper()), url, **kwargs
        )
        pairs = []
        try:
            pairs = list(response.headers.items())
        except Exception:
            try:
                pairs = [(key, response.headers.get(key)) for key in response.headers]
            except Exception:
                pairs = []
        cookies = {cookie.name: cookie.value for cookie in response.cookies}
        status = response.status
        status_code = status.as_int() if hasattr(status, "as_int") else int(status)
        return TLSResponse(
            int(status_code),
            ResponseHeaders(pairs),
            bytes(response.bytes()),
            str(getattr(response, "url", "") or url),
            cookies,
        )

    def close(self) -> None:
        close = getattr(self._client, "close", None)
        if callable(close):
            close()


class _WreqAdapter:
    backend = "wreq"

    def __init__(
        self,
        identity: Identity,
        target: TLSBackendTarget,
        *,
        proxy: Optional[str] = None,
        timeout: Optional[float] = None,
        **kwargs: Any,
    ) -> None:
        import wreq

        self._mod = wreq
        options: dict[str, Any] = {
            "emulation": getattr(wreq.Emulation, target.target),
            "cookie_store": True,
        }
        options.update(target.options)
        if proxy:
            options["proxies"] = [wreq.Proxy.all(proxy)]
        if timeout is not None:
            options["timeout"] = _dt.timedelta(seconds=float(timeout))
        options.update(kwargs)
        self._client = wreq.blocking.Client(**options)

    def request(
        self,
        method: str,
        url: str,
        *,
        headers: Optional[Mapping[str, str]] = None,
        body: Optional[bytes] = None,
        timeout: Optional[float] = None,
    ) -> TLSResponse:
        kwargs: dict[str, Any] = {}
        if headers is not None:
            kwargs["headers"] = dict(headers)
        if body is not None:
            kwargs["body"] = body
        if timeout is not None:
            kwargs["timeout"] = _dt.timedelta(seconds=float(timeout))
        response = self._client.request(
            getattr(self._mod.Method, method.upper()), url, **kwargs
        )
        pairs = []
        try:
            pairs = list(response.headers)
        except Exception:
            try:
                pairs = [(key, response.headers.get(key)) for key in response.headers.keys()]
            except Exception:
                pairs = []
        cookies = {cookie.name: cookie.value for cookie in response.cookies}
        status = response.status
        status_code = status.as_int() if hasattr(status, "as_int") else int(status)
        return TLSResponse(
            int(status_code),
            ResponseHeaders(pairs),
            bytes(response.bytes()),
            str(getattr(response, "url", "") or url),
            cookies,
        )

    def close(self) -> None:
        close = getattr(self._client, "close", None)
        if callable(close):
            close()


class _TlsClientAdapter:
    backend = "tls_client"

    def __init__(
        self,
        identity: Identity,
        target: TLSBackendTarget,
        *,
        proxy: Optional[str] = None,
        timeout: Optional[float] = None,
        **kwargs: Any,
    ) -> None:
        import tls_client

        self._proxy = proxy
        options: dict[str, Any] = {"client_identifier": target.target}
        options.update(target.options)
        options.update(kwargs)
        self._client = tls_client.Session(**options)

    def request(
        self,
        method: str,
        url: str,
        *,
        headers: Optional[Mapping[str, str]] = None,
        body: Optional[bytes] = None,
        timeout: Optional[float] = None,
    ) -> TLSResponse:
        kwargs: dict[str, Any] = {
            "headers": dict(headers or {}),
            "timeout_seconds": timeout if timeout is not None else 30.0,
            "allow_redirects": True,
        }
        if body is not None:
            kwargs["data"] = body
        if self._proxy:
            kwargs["proxy"] = self._proxy
        response = self._client.execute_request(method.upper(), url, **kwargs)
        pairs = list(response.headers.items()) if hasattr(response.headers, "items") else []
        cookies = {}
        try:
            cookies = {cookie.name: cookie.value for cookie in response.cookies}
        except Exception:
            pass
        return TLSResponse(
            int(response.status_code),
            ResponseHeaders(pairs),
            bytes(response.content),
            str(getattr(response, "url", "") or url),
            cookies,
        )

    def close(self) -> None:
        close = getattr(self._client, "close", None)
        if callable(close):
            close()


_ADAPTERS = {
    "impit": _ImpitAdapter,
    "primp": _PrimpAdapter,
    "rnet": _RnetAdapter,
    "wreq": _WreqAdapter,
    "tls_client": _TlsClientAdapter,
}


class TLSSession:
    """Requests-like wrapper around an optional TLS impersonation backend."""

    def __init__(self, identity: Identity, backend: str, adapter: Any) -> None:
        self.identity = identity
        self.backend = backend
        self._adapter = adapter
        self.cookies = CookieStore()

    def request(
        self,
        method: str,
        url: str,
        *,
        headers: Optional[Mapping[str, str]] = None,
        data: Any = None,
        content: Any = None,
        json: Any = None,
        timeout: Optional[float] = None,
        **_: Any,
    ) -> TLSResponse:
        body = content if content is not None else data
        if json is not None and body is None:
            body = _json.dumps(json, separators=(",", ":")).encode("utf-8")
        if isinstance(body, str):
            body = body.encode("utf-8")
        response = self._adapter.request(
            method, url, headers=headers, body=body, timeout=timeout
        )
        self.cookies.update_from_headers(response.headers)
        self.cookies.update(response.cookies)
        return response

    def get(self, url: str, **kwargs: Any) -> TLSResponse:
        return self.request("GET", url, **kwargs)

    def post(self, url: str, data: Any = None, json: Any = None, **kwargs: Any) -> TLSResponse:
        return self.request("POST", url, data=data, json=json, **kwargs)

    def close(self) -> None:
        close = getattr(self._adapter, "close", None)
        if callable(close):
            close()

    def __enter__(self) -> "TLSSession":
        return self

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        self.close()


def create_curl_session(
    identity: Identity,
    *,
    async_session: bool = False,
    proxy: Optional[str] = None,
    **kwargs: Any,
):
    """Create a curl_cffi Session/AsyncSession with the profile's TLS target.

    The caller should send identity.rest_headers(token, json_body=...) or
    identity.unauthenticated_headers() on every request.
    """
    try:
        from curl_cffi import requests as curl_requests
    except ImportError as exc:  # pragma: no cover - optional dependency
        raise RuntimeError(
            "curl_cffi is required for TLS-impersonating requests "
            "(pip install curl_cffi)"
        ) from exc
    cls = curl_requests.AsyncSession if async_session else curl_requests.Session
    options: dict[str, Any] = {
        "impersonate": identity.profile.tls_impersonate,
        "default_headers": False,
    }
    if proxy:
        options["proxy"] = proxy
    options.update(kwargs)
    return cls(**options)


def create_tls_session(
    identity: Identity,
    *,
    backend: str = "auto",
    async_session: bool = False,
    proxy: Optional[str] = None,
    timeout: Optional[float] = None,
    **kwargs: Any,
):
    """Create a requests-like session using the selected TLS impersonation backend.

    ``backend="auto"`` prefers ``impit`` when it supports the profile, then
    falls back to ``curl_cffi`` and the other installed backends.  Pass
    ``backend="curl_cffi"``, ``"impit"``, ``"primp"``, ``"rnet"``, ``"wreq"``,
    or ``"tls_client"`` to force a specific engine.
    """
    if async_session:
        if normalize_tls_backend(backend) not in ("auto", "curl_cffi"):
            raise RuntimeError("async_session is only supported with curl_cffi")
        resolve_tls_backend(identity, "curl_cffi")
        return create_curl_session(
            identity,
            async_session=True,
            proxy=proxy,
            **kwargs,
        )
    selected = resolve_tls_backend(identity, backend)
    if selected == "curl_cffi":
        return create_curl_session(
            identity,
            async_session=async_session,
            proxy=proxy,
            **kwargs,
        )
    target = tls_target_for_backend(identity.profile, selected, strict=False)
    if target is None:
        raise RuntimeError(
            f"TLS backend {selected!r} does not support profile "
            f"{identity.profile.id!r} (tls_impersonate={identity.profile.tls_impersonate!r})"
        )
    adapter_cls = _ADAPTERS[selected]
    adapter = adapter_cls(
        identity,
        target,
        proxy=proxy,
        timeout=timeout,
        **kwargs,
    )
    return TLSSession(identity, selected, adapter)


create_http_session = create_tls_session
