"""Optional curl_cffi transport helper matching the identity's TLS profile."""
from __future__ import annotations

from typing import Any, Optional

from .identity import Identity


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
