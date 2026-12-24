"""Minimal, low-risk Discord token validation.

A probe that sends ``X-Super-Properties`` with a mismatched ``browser`` field
invalidates the token within seconds even though the probe itself returns 200.
The checker in this module deliberately sends only the minimal header set used
by the token checker that was observed to leave a Chrome 159 macOS token alive:
no ``X-Super-Properties``, cookies, fingerprint, client hints, or browser
fetch metadata.
"""
from __future__ import annotations

import json
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from typing import Any, Callable, Optional

from .models import accept_language_for, discord_locale_for
from .providers import decode_body, read_urllib_body

DISCORD_API_BASE = "https://discord.com/api/v9"
DEFAULT_CHECKER_USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)


@dataclass(frozen=True)
class TokenCheckResult:
    """Result of a minimal ``GET /users/@me`` token check.

    The token is never stored in the result or included in ``as_dict()``.
    """

    status: int
    ok: bool
    user: dict[str, Any] = field(default_factory=dict)
    error: str = ""
    code: Any = None
    retry_after: Optional[float] = None

    def as_dict(self) -> dict[str, Any]:
        data: dict[str, Any] = {"status": self.status, "ok": self.ok}
        if self.user:
            data["user"] = dict(self.user)
        if self.error:
            data["error"] = self.error
        if self.code is not None:
            data["code"] = self.code
        if self.retry_after is not None:
            data["retry_after"] = self.retry_after
        return data


def checker_headers(
    token: str,
    *,
    user_agent: str = DEFAULT_CHECKER_USER_AGENT,
    locale: str = "en-US",
) -> dict[str, str]:
    """Build the minimal checker headers (no ``X-Super-Properties``)."""
    if not token:
        raise ValueError("token is required")
    return {
        "Authorization": token,
        "Accept": "*/*",
        "Accept-Language": accept_language_for(locale),
        "User-Agent": user_agent,
        "X-Discord-Locale": discord_locale_for(locale),
        "X-Debug-Options": "bugReporterEnabled",
        "Content-Type": "application/json",
    }


def _decode_json(raw: bytes) -> Any:
    if not raw:
        return None
    try:
        return json.loads(raw.decode("utf-8"))
    except Exception:
        return None


def _header_value(headers: Any, name: str) -> str:
    if headers is None:
        return ""
    try:
        value = headers.get(name, "")
        if value:
            return str(value)
    except Exception:
        pass
    try:
        for key, value in headers.items():
            if str(key).lower() == name.lower():
                return str(value or "")
    except Exception:
        pass
    return ""


def _retry_after(data: Any, headers: Any) -> Optional[float]:
    if isinstance(data, dict):
        for key in ("retry_after", "retryAfter"):
            value = data.get(key)
            if isinstance(value, (int, float)):
                return max(0.0, float(value))
    raw = _header_value(headers, "Retry-After") or _header_value(headers, "retry-after")
    if raw:
        try:
            return max(0.0, float(raw))
        except ValueError:
            pass
    return None


def check_token(
    token: str,
    *,
    user_agent: str = DEFAULT_CHECKER_USER_AGENT,
    locale: str = "en-US",
    timeout: float = 20.0,
    api_base: str = DISCORD_API_BASE,
    urlopen: Optional[Callable[..., Any]] = None,
) -> TokenCheckResult:
    """Check a token with the minimal header set.

    This is intentionally a single ``GET /users/@me`` request. It does not
    retry, does not send ``X-Super-Properties``, and never returns the token.
    """
    headers = checker_headers(token, user_agent=user_agent, locale=locale)
    request = urllib.request.Request(
        api_base.rstrip("/") + "/users/@me",
        headers=headers,
        method="GET",
    )
    opener = urlopen or urllib.request.urlopen
    try:
        with opener(request, timeout=timeout) as response:
            status = int(
                getattr(response, "status", 0) or getattr(response, "code", 0)
            )
            body = read_urllib_body(response)
    except urllib.error.HTTPError as exc:
        status = int(exc.code)
        raw = b""
        try:
            raw = exc.read()
        except Exception:
            pass
        encoding = _header_value(exc.headers, "Content-Encoding")
        data = _decode_json(decode_body(raw, encoding))
        message = ""
        code: Any = None
        if isinstance(data, dict):
            message = str(data.get("message") or "")
            code = data.get("code")
        return TokenCheckResult(
            status=status,
            ok=False,
            error=message or f"HTTP {status}",
            code=code,
            retry_after=_retry_after(data, exc.headers),
        )
    except urllib.error.URLError as exc:
        return TokenCheckResult(
            status=0,
            ok=False,
            error=f"request failed: {exc.reason}",
        )
    except OSError as exc:
        return TokenCheckResult(
            status=0,
            ok=False,
            error=f"request failed: {exc}",
        )

    data = _decode_json(body)
    if 200 <= status < 300:
        user = dict(data) if isinstance(data, dict) else {}
        return TokenCheckResult(status=status, ok=True, user=user)
    message = ""
    code = None
    if isinstance(data, dict):
        message = str(data.get("message") or "")
        code = data.get("code")
    return TokenCheckResult(
        status=status,
        ok=False,
        error=message or f"HTTP {status}",
        code=code,
        retry_after=_retry_after(data, None),
    )
