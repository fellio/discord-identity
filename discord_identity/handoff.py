"""REST-only Discord authentication handoff (create + exchange)."""
from __future__ import annotations

import json
import time
import urllib.error
import urllib.request
import uuid
from dataclasses import dataclass, field
from typing import Any, Callable, Mapping, Optional

from .checker import checker_headers
from .identity import Identity
from .properties import compact_json
from .providers import URLLIB_ACCEPT_ENCODING, decode_body, read_urllib_body
from .transport import create_tls_session, normalize_tls_backend

DISCORD_API_BASE = "https://discord.com/api/v9"
HANDOFF_PATH = "/auth/handoff"
HANDOFF_EXCHANGE_PATH = "/auth/handoff/exchange"
REDACTED = "<REDACTED>"


class HandoffError(RuntimeError):
    """Non-2xx response or malformed payload from a handoff endpoint."""

    def __init__(
        self,
        status: int,
        code: Any = None,
        message: str = "",
        errors: Any = None,
        body: Any = None,
    ) -> None:
        self.status = int(status)
        self.code = code
        self.message = message or f"HTTP {status}"
        self.errors = errors
        self.body = body
        super().__init__(self.__str__())

    def __str__(self) -> str:
        code = f" (code={self.code})" if self.code is not None else ""
        return f"Discord handoff request failed: HTTP {self.status}: {self.message}{code}"


@dataclass(frozen=True)
class HandoffToken:
    """Created handoff token; `handoff_token` is redacted in repr."""

    key: str
    handoff_token: str = field(repr=False)

    def as_dict(self, *, show_token: bool = False) -> dict[str, Any]:
        return {
            "key": self.key,
            "handoff_token": self.handoff_token if show_token else REDACTED,
        }


@dataclass(frozen=True)
class HandoffResult:
    """Exchanged auth token; `cookies` are new cookies set by the response."""

    token: str = field(repr=False)
    user: dict[str, Any] = field(default_factory=dict)
    cookies: str = field(default="", repr=False)

    def as_dict(
        self, *, show_token: bool = False, show_cookies: bool = False
    ) -> dict[str, Any]:
        return {
            "token": self.token if show_token else REDACTED,
            "user": dict(self.user),
            "cookies": (
                self.cookies
                if show_cookies
                else (REDACTED if self.cookies else "")
            ),
        }


@dataclass
class _RawResponse:
    status: int
    headers: Any
    body: bytes


def _header_values(headers: Any, name: str) -> list[str]:
    if headers is None:
        return []
    get_list = getattr(headers, "get_list", None)
    if callable(get_list):
        values = get_list(name)
        if values:
            return [str(value) for value in values]
    get_all = getattr(headers, "get_all", None)
    if callable(get_all):
        values = get_all(name)
        if values:
            return [str(value) for value in values]
    if isinstance(headers, Mapping):
        for key, value in headers.items():
            if str(key).lower() != name.lower():
                continue
            if isinstance(value, (list, tuple)):
                return [str(item) for item in value]
            return [str(value)]
    return []


def _response_bytes(response: Any) -> bytes:
    body = getattr(response, "content", None)
    if body is None:
        body = getattr(response, "body", b"")
    if isinstance(body, str):
        body = body.encode("utf-8")
    return bytes(body or b"")


def _send_once(
    identity: Identity,
    method: str,
    url: str,
    headers: Mapping[str, str],
    data: bytes,
    timeout: float,
    session: Any,
    backend: str = "auto",
) -> _RawResponse:
    if session is not None:
        response = session.request(
            method, url, headers=headers, data=data, timeout=timeout
        )
        return _RawResponse(
            status=int(
                getattr(response, "status_code", getattr(response, "status", 0))
            ),
            headers=getattr(response, "headers", None),
            body=_response_bytes(response),
        )

    try:
        tls_session = create_tls_session(identity, backend=backend)
    except RuntimeError:
        if normalize_tls_backend(backend) != "auto":
            raise
        tls_session = None
    if tls_session is not None:
        try:
            response = tls_session.request(
                method, url, headers=headers, data=data, timeout=timeout
            )
            return _RawResponse(
                status=int(
                    getattr(response, "status_code", getattr(response, "status", 0))
                ),
                headers=getattr(response, "headers", None),
                body=_response_bytes(response),
            )
        finally:
            tls_session.close()

    request_headers = dict(headers)
    if request_headers.get("Accept-Encoding"):
        request_headers["Accept-Encoding"] = URLLIB_ACCEPT_ENCODING
    request = urllib.request.Request(
        url, method=method, headers=request_headers, data=data
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            status = int(
                getattr(response, "status", 0) or getattr(response, "code", 0)
            )
            return _RawResponse(
                status=status,
                headers=response.headers,
                body=read_urllib_body(response),
            )
    except urllib.error.HTTPError as exc:
        raw = b""
        try:
            raw = exc.read()
        except Exception:
            pass
        encoding = ""
        try:
            if exc.headers is not None:
                encoding = exc.headers.get("Content-Encoding", "") or ""
        except Exception:
            pass
        return _RawResponse(
            status=int(exc.code),
            headers=exc.headers,
            body=decode_body(raw, encoding),
        )


def _decode_json(raw: _RawResponse) -> Any:
    if not raw.body:
        return None
    try:
        return json.loads(raw.body.decode("utf-8"))
    except Exception:
        return None


def _retry_after(raw: _RawResponse) -> Optional[float]:
    data = _decode_json(raw)
    if isinstance(data, Mapping):
        for key in ("retry_after", "retryAfter"):
            value = data.get(key)
            if isinstance(value, (int, float)):
                return max(0.0, float(value))
    for name in ("Retry-After", "retry-after"):
        for value in _header_values(raw.headers, name):
            try:
                return max(0.0, float(value))
            except ValueError:
                pass
    return None


def _request_with_retries(
    identity: Identity,
    method: str,
    path: str,
    headers: Mapping[str, str],
    data: bytes,
    *,
    session: Any = None,
    backend: str = "auto",
    timeout: float = 20.0,
    retries: int = 2,
    sleep: Callable[[float], None] = time.sleep,
    api_base: str = DISCORD_API_BASE,
    max_retry_wait: float = 60.0,
) -> _RawResponse:
    url = api_base.rstrip("/") + path
    attempts = max(0, int(retries)) + 1
    last_error: Optional[Exception] = None
    for attempt in range(attempts):
        try:
            raw = _send_once(identity, method, url, headers, data, timeout, session, backend)
        except Exception as exc:
            last_error = exc
            if attempt < attempts - 1:
                sleep(min(0.5 * (2**attempt), max_retry_wait))
                continue
            raise
        if raw.status == 429 or raw.status >= 500:
            if attempt < attempts - 1:
                wait = _retry_after(raw)
                if wait is None:
                    wait = min(0.5 * (2**attempt), max_retry_wait)
                sleep(min(wait, max_retry_wait))
                continue
        return raw
    if last_error is not None:
        raise last_error
    raise RuntimeError(f"request failed: {url}")


def _error_from_response(raw: _RawResponse) -> HandoffError:
    data = _decode_json(raw)
    if isinstance(data, Mapping):
        code = data.get("code")
        message = str(data.get("message") or f"HTTP {raw.status}")
        errors = data.get("errors")
    else:
        code = None
        message = raw.body.decode("utf-8", errors="replace")[:200] or f"HTTP {raw.status}"
        errors = None
    return HandoffError(raw.status, code, message, errors, data)


def _set_cookie_pairs(headers: Any) -> dict[str, str]:
    pairs: dict[str, str] = {}
    for raw in _header_values(headers, "Set-Cookie"):
        first = raw.split(";", 1)[0].strip()
        if "=" not in first:
            continue
        name, value = first.split("=", 1)
        name = name.strip()
        if name:
            pairs[name] = value.strip()
    return pairs


def _parse_cookie_header(cookie_header: str) -> dict[str, str]:
    pairs: dict[str, str] = {}
    for part in (cookie_header or "").split(";"):
        part = part.strip()
        if not part or "=" not in part:
            continue
        name, value = part.split("=", 1)
        name = name.strip()
        if name:
            pairs[name] = value.strip()
    return pairs


def _merge_cookies(identity: Identity, new_pairs: Mapping[str, str]) -> str:
    if not new_pairs:
        return ""
    existing = _parse_cookie_header(identity.cookies)
    existing.update(new_pairs)
    identity.cookies = "; ".join(f"{key}={value}" for key, value in existing.items())
    return "; ".join(f"{key}={value}" for key, value in new_pairs.items())


def create_handoff_token(
    identity: Identity,
    auth_token: str,
    *,
    key: Optional[str] = None,
    session: Any = None,
    backend: str = "auto",
    timeout: float = 20.0,
    retries: int = 2,
    sleep: Callable[[float], None] = time.sleep,
    api_base: str = DISCORD_API_BASE,
    minimal_headers: bool = False,
) -> HandoffToken:
    if not auth_token:
        raise ValueError("auth_token is required to create a handoff token")
    handoff_key = key or str(uuid.uuid4())
    if minimal_headers:
        headers = checker_headers(auth_token)
    else:
        headers = identity.rest_headers(
            auth_token,
            include_cookies=True,
            include_fingerprint=True,
            json_body=True,
        )
    payload = compact_json({"key": handoff_key}).encode("utf-8")
    raw = _request_with_retries(
        identity,
        "POST",
        HANDOFF_PATH,
        headers,
        payload,
        session=session,
        backend=backend,
        timeout=timeout,
        retries=retries,
        sleep=sleep,
        api_base=api_base,
    )
    _merge_cookies(identity, _set_cookie_pairs(raw.headers))
    if not (200 <= raw.status < 300):
        raise _error_from_response(raw)
    data = _decode_json(raw)
    handoff_token = data.get("handoff_token") if isinstance(data, Mapping) else None
    if not isinstance(handoff_token, str) or not handoff_token:
        raise HandoffError(
            raw.status, None, "handoff_token missing from response", None, data
        )
    return HandoffToken(key=handoff_key, handoff_token=handoff_token)


def exchange_handoff_token(
    identity: Identity,
    *,
    key: str,
    handoff_token: str,
    session: Any = None,
    backend: str = "auto",
    timeout: float = 20.0,
    retries: int = 2,
    sleep: Callable[[float], None] = time.sleep,
    api_base: str = DISCORD_API_BASE,
) -> HandoffResult:
    if not key:
        raise ValueError("key is required to exchange a handoff token")
    if not handoff_token:
        raise ValueError("handoff_token is required to exchange a handoff token")
    headers = identity.rest_headers(
        None,
        include_cookies=True,
        include_fingerprint=True,
        json_body=True,
    )
    headers.pop("Authorization", None)
    payload = compact_json(
        {"key": key, "handoff_token": handoff_token}
    ).encode("utf-8")
    raw = _request_with_retries(
        identity,
        "POST",
        HANDOFF_EXCHANGE_PATH,
        headers,
        payload,
        session=session,
        backend=backend,
        timeout=timeout,
        retries=retries,
        sleep=sleep,
        api_base=api_base,
    )
    set_cookies = _merge_cookies(identity, _set_cookie_pairs(raw.headers))
    if not (200 <= raw.status < 300):
        raise _error_from_response(raw)
    data = _decode_json(raw)
    token = data.get("token") if isinstance(data, Mapping) else None
    if not isinstance(token, str) or not token:
        raise HandoffError(raw.status, None, "token missing from response", None, data)
    user = data.get("user") if isinstance(data, Mapping) else None
    return HandoffResult(
        token=token,
        user=dict(user) if isinstance(user, Mapping) else {},
        cookies=set_cookies,
    )


def handoff_identity(
    source_identity: Identity,
    target_identity: Identity,
    auth_token: str,
    *,
    key: Optional[str] = None,
    source_session: Any = None,
    target_session: Any = None,
    backend: str = "auto",
    timeout: float = 20.0,
    retries: int = 2,
    sleep: Callable[[float], None] = time.sleep,
    api_base: str = DISCORD_API_BASE,
    source_minimal_headers: bool = False,
) -> HandoffResult:
    created = create_handoff_token(
        source_identity,
        auth_token,
        key=key,
        session=source_session,
        backend=backend,
        timeout=timeout,
        retries=retries,
        sleep=sleep,
        api_base=api_base,
        minimal_headers=source_minimal_headers,
    )
    return exchange_handoff_token(
        target_identity,
        key=created.key,
        handoff_token=created.handoff_token,
        session=target_session,
        backend=backend,
        timeout=timeout,
        retries=retries,
        sleep=sleep,
        api_base=api_base,
    )
