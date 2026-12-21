"""Stateful Discord client identity: REST headers, Gateway headers and IDENTIFY."""
from __future__ import annotations

import time
import uuid
from datetime import datetime, timezone as dt_timezone
from pathlib import Path
from typing import Any, Mapping, Optional

from .catalog import get_profile
from .models import (
    Profile,
    accept_language_for,
    discord_locale_for,
    normalize_locale,
)
from .properties import (
    build_super_properties,
    compact_json,
    encode_super_properties,
    generate_launch_signature,
    generate_mobile_launch_signature,
)

HEARTBEAT_SESSION_TTL = 30 * 60


def local_timezone() -> str:
    try:
        target = Path("/etc/localtime").resolve()
        parts = target.parts
        if "zoneinfo" in parts:
            zone = "/".join(parts[parts.index("zoneinfo") + 1 :])
            if zone:
                return zone
    except OSError:
        pass
    try:
        zone = Path("/etc/timezone").read_text(encoding="utf-8").strip()
        if zone:
            return zone
    except OSError:
        pass
    return "UTC"


def normalize_cookies(value: Any) -> str:
    if not value:
        return ""
    if isinstance(value, str):
        return value.strip().rstrip(";")
    if isinstance(value, Mapping):
        return "; ".join(f"{k}={v}" for k, v in value.items() if k)
    if isinstance(value, (list, tuple)):
        return "; ".join(f"{k}={v}" for k, v in value if k)
    return str(value)


class Identity:
    """One coherent client session.

    All headers, X-Super-Properties, Gateway IDENTIFY properties and session
    IDs derive from this object. Keep one Identity per token and do not probe
    the token with a different identity.
    """

    def __init__(
        self,
        profile: Profile | str,
        *,
        locale: Optional[str] = None,
        timezone: Optional[str] = None,
        app_state: Optional[str] = None,
        launch_id: Optional[str] = None,
        launch_signature: Optional[str] = None,
        heartbeat_session_id: Optional[str] = None,
        installation_id: Optional[str] = None,
        fingerprint: Optional[str] = None,
        cookies: Any = None,
        device_vendor_id: Optional[str] = None,
        initialization_timestamp: Optional[datetime] = None,
        heartbeat_ttl: int = HEARTBEAT_SESSION_TTL,
    ) -> None:
        self.profile = get_profile(profile) if isinstance(profile, str) else profile
        self.locale = normalize_locale(locale or self.profile.locale)
        self.timezone = timezone or self.profile.timezone or local_timezone()
        self.app_state = app_state or self.profile.default_app_state
        self.launch_id = launch_id or str(uuid.uuid4())
        if launch_signature:
            self.launch_signature = launch_signature
        elif self.profile.kind == "mobile_app":
            self.launch_signature = generate_mobile_launch_signature()
        else:
            self.launch_signature = generate_launch_signature()
        self.heartbeat_session_id = heartbeat_session_id or str(uuid.uuid4())
        self.heartbeat_ttl = max(1, int(heartbeat_ttl))
        self._heartbeat_rotated_at = time.monotonic()
        self.initialization_timestamp = initialization_timestamp or datetime.now(dt_timezone.utc)
        self.installation_id = installation_id or ""
        self.fingerprint = fingerprint or ""
        self.cookies = normalize_cookies(cookies)
        self.analytics_token = ""
        self.user_id = ""
        self.session_id = ""
        self.device_vendor_id = device_vendor_id or self.profile.device_vendor_id
        if self.profile.kind == "mobile_app" and not self.device_vendor_id:
            self.device_vendor_id = str(uuid.uuid4())
            if self.profile.platform == "ios":
                self.device_vendor_id = self.device_vendor_id.upper()

    # -- session lifecycle ------------------------------------------------
    def rotate_heartbeat_if_needed(
        self, *, force: bool = False, now: Optional[float] = None
    ) -> bool:
        current = time.monotonic() if now is None else now
        if force or (current - self._heartbeat_rotated_at) >= self.heartbeat_ttl:
            self.heartbeat_session_id = str(uuid.uuid4())
            self._heartbeat_rotated_at = current
            return True
        return False

    def apply_experiments(
        self,
        data: Mapping[str, Any],
        *,
        cookies: Any = None,
        installation_id: Optional[str] = None,
    ) -> "Identity":
        if isinstance(data, Mapping):
            fp = data.get("fingerprint")
            if isinstance(fp, str) and fp:
                self.fingerprint = fp
            inst = data.get("installation") or data.get("installation_id")
            if isinstance(inst, str) and inst:
                self.installation_id = inst
        if installation_id:
            self.installation_id = installation_id
        if cookies is not None:
            self.cookies = normalize_cookies(cookies)
        return self

    def apply_apex_experiments(self, data: Mapping[str, Any]) -> "Identity":
        if isinstance(data, Mapping):
            inst = data.get("installation")
            if isinstance(inst, str) and inst:
                self.installation_id = inst
        return self

    def apply_ready(self, data: Mapping[str, Any]) -> "Identity":
        """Persist READY metadata: analytics token, user id, installation id."""
        if not isinstance(data, Mapping):
            return self
        analytics = data.get("analytics_token")
        if isinstance(analytics, str) and analytics:
            self.analytics_token = analytics
        user = data.get("user")
        if isinstance(user, Mapping):
            uid = user.get("id")
            if uid is not None:
                self.user_id = str(uid)
        session = data.get("session_id")
        if isinstance(session, str) and session:
            self.session_id = session
        inst = data.get("installation")
        if isinstance(inst, str) and inst:
            self.installation_id = inst
        apex = data.get("apex_experiments")
        if isinstance(apex, Mapping):
            apex_inst = apex.get("installation")
            if isinstance(apex_inst, str) and apex_inst:
                self.installation_id = apex_inst
        return self

    # -- properties -------------------------------------------------------
    def super_properties(self) -> dict[str, Any]:
        self.rotate_heartbeat_if_needed()
        return build_super_properties(
            self.profile,
            launch_id=self.launch_id,
            launch_signature=self.launch_signature,
            heartbeat_session_id=self.heartbeat_session_id,
            app_state=self.app_state,
            device_vendor_id=self.device_vendor_id,
            locale=self.locale,
        )

    def encoded_super_properties(self) -> str:
        return encode_super_properties(self.super_properties())

    def gateway_properties(self) -> dict[str, Any]:
        props = self.super_properties()
        props.update(self.profile.gateway_extra_dict())
        if self.installation_id:
            props["installation_id"] = self.installation_id
        return props

    # -- REST -------------------------------------------------------------
    def rest_headers(
        self,
        token: Optional[str] = None,
        *,
        include_cookies: bool = True,
        include_fingerprint: bool = True,
        json_body: bool = False,
        extra_headers: Optional[Mapping[str, str]] = None,
    ) -> dict[str, str]:
        p = self.profile
        headers: dict[str, str] = {}
        if p.uses_client_hints:
            headers.update(p.hint_dict())
        headers["Accept"] = "*/*"
        headers["Accept-Language"] = accept_language_for(self.locale)
        headers["Accept-Encoding"] = p.accept_encoding
        if p.browser_like:
            headers["Origin"] = "https://discord.com"
            headers["Referer"] = "https://discord.com/channels/@me"
            headers["Sec-Fetch-Dest"] = "empty"
            headers["Sec-Fetch-Mode"] = "cors"
            headers["Sec-Fetch-Site"] = "same-origin"
        headers["User-Agent"] = p.user_agent
        headers["X-Discord-Locale"] = discord_locale_for(self.locale)
        if p.uses_timezone:
            headers["X-Discord-Timezone"] = self.timezone
        if p.uses_debug_options:
            headers["X-Debug-Options"] = "bugReporterEnabled"
        headers["X-Super-Properties"] = self.encoded_super_properties()
        if include_fingerprint and p.uses_fingerprint and self.fingerprint:
            headers["X-Fingerprint"] = self.fingerprint
        if self.installation_id:
            headers["X-Installation-ID"] = self.installation_id
        if include_cookies and p.uses_cookies and self.cookies:
            headers["Cookie"] = self.cookies
        if token:
            headers["Authorization"] = token
        if json_body:
            headers["Content-Type"] = "application/json"
        if extra_headers:
            headers.update({k: str(v) for k, v in extra_headers.items() if v is not None})
        return headers

    def unauthenticated_headers(
        self, *, include_cookies: bool = True, json_body: bool = False
    ) -> dict[str, str]:
        return self.rest_headers(
            None,
            include_cookies=include_cookies,
            include_fingerprint=True,
            json_body=json_body,
        )

    # -- Gateway ----------------------------------------------------------
    def gateway_url(self, *, transport_compression: Optional[bool] = None) -> str:
        compress = (
            self.profile.transport_compression
            if transport_compression is None
            else transport_compression
        )
        url = "wss://gateway.discord.gg/?v=9&encoding=json"
        if compress:
            url += "&compress=zstd-stream"
        return url

    def gateway_connect_headers(self) -> dict[str, str]:
        p = self.profile
        headers: dict[str, str] = {}
        if p.uses_client_hints:
            headers.update(p.hint_dict())
        headers["Accept"] = "*/*"
        headers["Accept-Language"] = accept_language_for(self.locale)
        headers["Accept-Encoding"] = p.accept_encoding
        if p.browser_like:
            headers["Origin"] = "https://discord.com"
            headers["Sec-Fetch-Dest"] = "websocket"
            headers["Sec-Fetch-Mode"] = "websocket"
            headers["Sec-Fetch-Site"] = "cross-site"
        headers["Cache-Control"] = "no-cache"
        headers["Pragma"] = "no-cache"
        headers["User-Agent"] = p.user_agent
        headers["Sec-WebSocket-Extensions"] = "permessage-deflate; client_max_window_bits"
        return headers

    def gateway_identify(
        self,
        token: str,
        *,
        capabilities: Optional[int] = None,
        presence: Optional[Mapping[str, Any]] = None,
        compress: Optional[bool] = None,
        qos_token: Any = ...,
        client_state: Optional[Mapping[str, Any]] = None,
        include_installation: bool = True,
    ) -> dict[str, Any]:
        props = self.super_properties()
        props.update(self.profile.gateway_extra_dict())
        if include_installation and self.installation_id:
            props["installation_id"] = self.installation_id
        if presence is None:
            presence = {
                "status": "unknown",
                "since": 0,
                "activities": [],
                "afk": bool(self.profile.presence_afk),
            }
        if compress is None:
            compress = not self.profile.transport_compression
        if qos_token is ...:
            qos_token = self.profile.qos_token
        state: dict[str, Any] = {"guild_versions": {}}
        state.update(self.profile.client_state_dict())
        if client_state:
            state.update(client_state)
        payload: dict[str, Any] = {
            "op": 2,
            "d": {
                "token": token,
                "capabilities": self.profile.capabilities if capabilities is None else capabilities,
                "properties": props,
                "presence": dict(presence),
                "compress": bool(compress),
                "client_state": state,
            },
        }
        if qos_token is not None:
            payload["d"]["qos_token"] = qos_token
        return payload

    def gateway_identify_json(self, token: str, **kwargs: Any) -> str:
        return compact_json(self.gateway_identify(token, **kwargs))

    def qos_heartbeat_payload(
        self,
        sequence: Optional[int] = 0,
        *,
        active: bool = True,
        reasons: tuple[str, ...] = ("foregrounded",),
        version: Optional[int] = None,
    ) -> dict[str, Any]:
        version = (
            self.profile.qos_heartbeat_version if version is None else int(version)
        )
        return {
            "op": 40,
            "d": {
                "qos": {"ver": version, "active": active, "reasons": list(reasons)},
                "seq": sequence,
            },
        }

    def time_spent_payload(self) -> dict[str, Any]:
        return {
            "op": 41,
            "d": {
                "initialization_timestamp": int(
                    self.initialization_timestamp.timestamp() * 1000
                ),
                "session_id": self.heartbeat_session_id,
                "client_launch_id": self.launch_id,
            },
        }

    def describe(self) -> dict[str, Any]:
        p = self.profile
        return {
            "id": p.id,
            "kind": p.kind,
            "family": p.family,
            "platform": p.platform,
            "channel": p.channel,
            "experimental": p.experimental,
            "user_agent": p.user_agent,
            "browser": p.browser,
            "browser_version": p.browser_version,
            "client_version": p.client_version,
            "client_build_number": p.client_build_number,
            "native_build_number": p.native_build_number,
            "os": p.os_name,
            "os_version": p.os_version,
            "tls_impersonate": p.tls_impersonate,
            "notes": p.notes,
            "source_urls": list(p.source_urls),
        }
