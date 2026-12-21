"""Discord /science startup/render telemetry matching the web client.

Real Discord web startup emits (in order):
  libdiscore_loaded -> session_start_client -> app_ui_viewed ->
  ready_payload_received -> dm_list_viewed

The analytics token comes from Gateway READY (analytics_token) or
GET /users/@me?with_analytics_token=true. Every event gets a client_uuid
derived from the user/fingerprint, a monotonic event_sequence_number, and
client_send_timestamp at submit time.
"""
from __future__ import annotations

import base64
import hashlib
import struct
import time
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Iterable, Mapping, Optional

from .identity import Identity
from .properties import compact_json
from .providers import request_json
from .render import RenderMetrics

SCIENCE_URL = "https://discord.com/api/v9/science"


class ClientUUID:
    """Discord's 24-byte client_uuid (user/fingerprint + timestamp + sequence)."""

    def __init__(
        self,
        seed: Any = "0",
        *,
        creation_time_ms: Optional[int] = None,
        random_prefix: Optional[int] = None,
    ) -> None:
        self.seed = seed
        self.creation_time_ms = (
            int(creation_time_ms)
            if creation_time_ms is not None
            else int(time.time() * 1000)
        )
        if random_prefix is None:
            import random

            value = int(4294967296 * random.random())
            self.random_prefix = value if value <= 2147483647 else value - 4294967296
        else:
            self.random_prefix = int(random_prefix)
        self._sequence_number = 0

    @staticmethod
    def _to_int(seed: Any) -> int:
        if isinstance(seed, int):
            return seed
        text = str(seed or "0").strip()
        if text.isdigit():
            return int(text)
        # Non-numeric seeds (e.g. a fingerprint) are hashed deterministically.
        digest = hashlib.sha256(text.encode("utf-8")).digest()
        return int.from_bytes(digest[:8], "little")

    @staticmethod
    def _i32(value: int) -> int:
        value &= 0xFFFFFFFF
        return value if value <= 0x7FFFFFFF else value - 0x100000000

    def generate(self, sequence_number: Optional[int] = None) -> str:
        if sequence_number is None:
            sequence_number = self._sequence_number
            self._sequence_number += 1
        value = self._to_int(self.seed)
        buf = bytearray(24)
        buf[0:4] = struct.pack("<i", self._i32(value & 0xFFFFFFFF))
        buf[4:8] = struct.pack("<i", self._i32(value >> 32))
        buf[8:12] = struct.pack("<i", self._i32(self.random_prefix))
        buf[12:16] = struct.pack("<i", self._i32(self.creation_time_ms & 0xFFFFFFFF))
        buf[16:20] = struct.pack("<i", self._i32(self.creation_time_ms >> 32))
        buf[20:24] = struct.pack("<i", self._i32(int(sequence_number)))
        return base64.b64encode(bytes(buf)).decode("ascii")


def _ms() -> int:
    return int(time.time() * 1000)


@dataclass
class ScienceEvent:
    type: str
    properties: dict[str, Any]

    def as_dict(self) -> dict[str, Any]:
        return {"type": self.type, "properties": dict(self.properties)}


class ScienceSession:
    """Builds realistic Discord client startup/render science batches."""

    def __init__(
        self,
        identity: Identity,
        *,
        analytics_token: str = "",
        user_id: Any = "",
        rendered_locale: Optional[str] = None,
        accessibility_features: int = 256,
        client_performance_memory: int = 0,
        client_performance_cpu: Optional[float] = None,
        cpu_core_count: int = 8,
        viewport_width: int = 1280,
        viewport_height: int = 720,
        app_state: Optional[str] = None,
        rtc_state: str = "DISCONNECTED",
        uptime_app: Optional[int] = None,
        uptime_process_renderer: Optional[int] = None,
        experimental_features: Iterable[str] = (),
        client_uuid_seed: Any = None,
        random_prefix: Optional[int] = None,
        creation_time_ms: Optional[int] = None,
        fingerprint: Optional[str] = None,
    ) -> None:
        self.identity = identity
        self.analytics_token = analytics_token or getattr(identity, "analytics_token", "")
        if user_id not in (None, ""):
            self.user_id = str(user_id)
        else:
            self.user_id = str(getattr(identity, "user_id", "") or "")
        self.rendered_locale = rendered_locale or identity.locale
        self.accessibility_features = int(accessibility_features)
        self.client_performance_memory = int(client_performance_memory)
        self.client_performance_cpu = client_performance_cpu
        self.cpu_core_count = int(cpu_core_count)
        self.viewport_width = int(viewport_width)
        self.viewport_height = int(viewport_height)
        self.app_state = app_state or identity.app_state
        self.rtc_state = rtc_state
        self.uptime_process_renderer = uptime_process_renderer
        self.experimental_features = list(experimental_features)
        self.fingerprint = fingerprint or identity.fingerprint or None
        self._started = time.monotonic()
        self._fixed_uptime = uptime_app
        seed = client_uuid_seed or self.user_id or self.fingerprint or "0"
        self.uuid_generator = ClientUUID(
            seed,
            creation_time_ms=creation_time_ms,
            random_prefix=random_prefix,
        )
        self.sequence_number = 0
        self.events: list[ScienceEvent] = []

    def uptime_app(self) -> int:
        if self._fixed_uptime is not None:
            return int(self._fixed_uptime)
        return max(0, int(time.monotonic() - self._started))

    def _base_properties(self) -> dict[str, Any]:
        self.sequence_number += 1
        props: dict[str, Any] = {
            "client_track_timestamp": _ms(),
            "client_heartbeat_session_id": self.identity.heartbeat_session_id,
            "event_sequence_number": self.sequence_number,
            "client_performance_memory": self.client_performance_memory,
            "cpu_core_count": self.cpu_core_count,
            "accessibility_features": self.accessibility_features,
            "rendered_locale": self.rendered_locale,
            "uptime_app": self.uptime_app(),
            "launch_signature": self.identity.launch_signature,
            "client_app_state": self.app_state,
            "client_rtc_state": self.rtc_state,
            "client_viewport_width": self.viewport_width,
            "client_viewport_height": self.viewport_height,
            "client_uuid": self.uuid_generator.generate(self.sequence_number),
        }
        if self.client_performance_cpu is not None:
            props["client_performance_cpu"] = self.client_performance_cpu
        if self.uptime_process_renderer is not None:
            props["uptime_process_renderer"] = int(self.uptime_process_renderer)
        return props

    def add(
        self,
        event_type: str,
        properties: Optional[Mapping[str, Any]] = None,
        *,
        fingerprint: Optional[str] = None,
    ) -> ScienceEvent:
        props = self._base_properties()
        if properties:
            props.update({k: v for k, v in properties.items() if v is not None})
        event = ScienceEvent(type=event_type, properties=props)
        if fingerprint or self.fingerprint:
            # The real client only includes fingerprint when one was passed to track().
            if fingerprint is not None:
                event.properties.setdefault("fingerprint", fingerprint)
        self.events.append(event)
        return event

    # -- standard startup / render events ---------------------------------
    def libdiscore_loaded(
        self,
        *,
        success: bool = True,
        error: Optional[str] = None,
        experimental_features: Optional[Iterable[str]] = None,
    ) -> ScienceEvent:
        props: dict[str, Any] = {
            "success": bool(success),
            "experimental_features": list(
                self.experimental_features
                if experimental_features is None
                else experimental_features
            ),
        }
        if error:
            props["error"] = error[:1000]
        return self.add("libdiscore_loaded", props)

    def session_start_client(self) -> ScienceEvent:
        return self.add("session_start_client", {})

    def app_ui_viewed(
        self,
        metrics: Optional[RenderMetrics] = None,
        *,
        screen_name: Optional[str] = None,
        duration_ms_since_app_opened: Optional[int] = None,
        app_hardware_acceleration_enabled: Optional[bool] = None,
        load_id: Optional[str] = None,
        referrer: Optional[str] = None,
    ) -> ScienceEvent:
        m = metrics or RenderMetrics.sample()
        props: dict[str, Any] = {
            "total_compressed_byte_size": m.total_compressed_byte_size,
            "total_uncompressed_byte_size": m.total_uncompressed_byte_size,
            "total_transfer_byte_size": m.total_transfer_byte_size,
            "js_compressed_byte_size": m.js_compressed_byte_size,
            "js_uncompressed_byte_size": m.js_uncompressed_byte_size,
            "js_transfer_byte_size": m.js_transfer_byte_size,
            "css_compressed_byte_size": m.css_compressed_byte_size,
            "css_uncompressed_byte_size": m.css_uncompressed_byte_size,
            "css_transfer_byte_size": m.css_transfer_byte_size,
            "load_id": load_id or m.load_id or str(uuid.uuid4()),
            "screen_name": screen_name or m.screen_name or "friends",
            "duration_ms_since_app_opened": (
                int(duration_ms_since_app_opened)
                if duration_ms_since_app_opened is not None
                else int(m.duration_ms_since_app_opened)
            ),
            "app_hardware_acceleration_enabled": (
                bool(app_hardware_acceleration_enabled)
                if app_hardware_acceleration_enabled is not None
                else bool(m.app_hardware_acceleration_enabled)
            ),
        }
        if referrer is not None:
            props["referrer"] = referrer
        return self.add("app_ui_viewed", props)

    def ready_payload_received(
        self,
        *,
        compressed_byte_size: int = 13378,
        uncompressed_byte_size: int = 53363,
        compression_algorithm: Optional[str] = None,
        packing_algorithm: str = "json",
        unpack_duration_ms: int = 1,
        identify_total_server_duration_ms: int = 336,
        identify_api_duration_ms: int = 260,
        identify_guilds_duration_ms: int = 0,
        num_guilds: int = 0,
        num_guild_channels: int = 0,
        num_guild_category_channels: int = 0,
        presences_size: int = 0,
        users_size: int = 0,
        read_states_size: int = 0,
        private_channels_size: int = 0,
        user_settings_size: int = 0,
        experiments_size: int = 0,
        user_guild_settings_size: int = 0,
        relationships_size: int = 0,
        remaining_data_size: int = 0,
        guild_channels_size: int = 0,
        guild_members_size: int = 0,
        guild_presences_size: int = 0,
        guild_roles_size: int = 0,
        guild_emojis_size: int = 0,
        guild_threads_size: int = 0,
        guild_stickers_size: int = 0,
        guild_events_size: int = 0,
        guild_features_size: int = 0,
        guild_remaining_data_size: int = 0,
        size_metrics_duration_ms: int = 0,
        identify_started_ms: Optional[int] = None,
        connection_started_ms: Optional[int] = None,
        is_reconnect: bool = False,
        is_fast_connect: bool = False,
        did_force_clear_guild_hashes: bool = False,
        identify_uncompressed_byte_size: int = 985,
        identify_compressed_byte_size: int = 606,
        had_cache_at_startup: bool = False,
        used_cache_at_startup: bool = False,
        **extra: Any,
    ) -> ScienceEvent:
        now = _ms()
        start = identify_started_ms if identify_started_ms is not None else now - identify_total_server_duration_ms
        conn = connection_started_ms if connection_started_ms is not None else start - 50
        if compression_algorithm is None:
            compression_algorithm = (
                "zstd-stream" if "zstd-stream" in self.identity.gateway_url() else "zlib-stream"
            )
        props: dict[str, Any] = {
            "compressed_byte_size": compressed_byte_size,
            "uncompressed_byte_size": uncompressed_byte_size,
            "compression_algorithm": compression_algorithm,
            "packing_algorithm": packing_algorithm,
            "unpack_duration_ms": unpack_duration_ms,
            "identify_total_server_duration_ms": identify_total_server_duration_ms,
            "identify_api_duration_ms": identify_api_duration_ms,
            "identify_guilds_duration_ms": identify_guilds_duration_ms,
            "num_guilds": num_guilds,
            "num_guild_channels": num_guild_channels,
            "num_guild_category_channels": num_guild_category_channels,
            "presences_size": presences_size,
            "users_size": users_size,
            "read_states_size": read_states_size,
            "private_channels_size": private_channels_size,
            "user_settings_size": user_settings_size,
            "experiments_size": experiments_size,
            "user_guild_settings_size": user_guild_settings_size,
            "relationships_size": relationships_size,
            "remaining_data_size": remaining_data_size,
            "guild_channels_size": guild_channels_size,
            "guild_members_size": guild_members_size,
            "guild_presences_size": guild_presences_size,
            "guild_roles_size": guild_roles_size,
            "guild_emojis_size": guild_emojis_size,
            "guild_threads_size": guild_threads_size,
            "guild_stickers_size": guild_stickers_size,
            "guild_events_size": guild_events_size,
            "guild_features_size": guild_features_size,
            "guild_remaining_data_size": guild_remaining_data_size,
            "size_metrics_duration_ms": size_metrics_duration_ms,
            "duration_ms_since_identify_start": max(0, now - start),
            "duration_ms_since_connection_start": max(0, now - conn),
            "duration_ms_since_emit_start": max(0, now - start),
            "is_reconnect": bool(is_reconnect),
            "is_fast_connect": bool(is_fast_connect),
            "did_force_clear_guild_hashes": bool(did_force_clear_guild_hashes),
            "identify_uncompressed_byte_size": identify_uncompressed_byte_size,
            "identify_compressed_byte_size": identify_compressed_byte_size,
            "had_cache_at_startup": bool(had_cache_at_startup),
            "used_cache_at_startup": bool(used_cache_at_startup),
        }
        props.update(extra)
        return self.add("ready_payload_received", props)

    def dm_list_viewed(
        self,
        *,
        num_users_visible: int = 0,
        num_users_visible_with_mobile_indicator: int = 0,
        visible_user_ids: Optional[Iterable[Any]] = None,
        accessibility_support_enabled: bool = False,
        accessibility_features: Optional[int] = None,
        changelog_dm_visible: bool = False,
    ) -> ScienceEvent:
        props: dict[str, Any] = {
            "accessibility_features": (
                int(accessibility_features)
                if accessibility_features is not None
                else 524544
            ),
            "accessibility_support_enabled": bool(accessibility_support_enabled),
            "num_users_visible": int(num_users_visible),
            "num_users_visible_with_mobile_indicator": int(
                num_users_visible_with_mobile_indicator
            ),
            "changelog_dm_visible": bool(changelog_dm_visible),
        }
        if visible_user_ids is not None:
            props["visible_user_ids"] = [str(v) for v in visible_user_ids]
        return self.add("dm_list_viewed", props)

    def startup_events(
        self,
        metrics: Optional[RenderMetrics] = None,
        *,
        ready_kwargs: Optional[Mapping[str, Any]] = None,
        dm_kwargs: Optional[Mapping[str, Any]] = None,
        reset: bool = True,
    ) -> list[ScienceEvent]:
        if reset:
            self.reset()
        if getattr(self.identity.profile, "include_libdiscore_loaded", True):
            self.libdiscore_loaded()
        self.session_start_client()
        self.app_ui_viewed(metrics)
        self.ready_payload_received(**(ready_kwargs or {}))
        self.dm_list_viewed(**(dm_kwargs or {}))
        return list(self.events)

    def connection_resumed(
        self,
        *,
        connect_time_ms: int = 0,
        resume_time_ms: int = 0,
        num_events: int = 0,
        largest_wait_time_ms: int = 0,
        initial_wait_time_ms: int = 0,
        total_wait_time_ms: int = 0,
    ) -> ScienceEvent:
        return self.add(
            "connection_resumed",
            {
                "connect_time_ms": connect_time_ms,
                "resume_time_ms": resume_time_ms,
                "num_events": num_events,
                "largest_wait_time_ms": largest_wait_time_ms,
                "initial_wait_time_ms": initial_wait_time_ms,
                "total_wait_time_ms": total_wait_time_ms,
            },
        )

    def reset(self) -> None:
        self.events.clear()
        self.sequence_number = 0
        self.uuid_generator = ClientUUID(
            self.uuid_generator.seed,
            creation_time_ms=self.uuid_generator.creation_time_ms,
            random_prefix=self.uuid_generator.random_prefix,
        )

    def payload(
        self,
        *,
        token: Optional[str] = None,
        include_send_timestamp: bool = True,
        events: Optional[Iterable[ScienceEvent]] = None,
    ) -> dict[str, Any]:
        token_value = token if token is not None else self.analytics_token
        source = list(self.events if events is None else events)
        send_ts = _ms()
        out: list[dict[str, Any]] = []
        for event in source:
            item = event.as_dict()
            if include_send_timestamp:
                item["properties"]["client_send_timestamp"] = send_ts
            out.append(item)
        return {"token": token_value, "events": out}

    def submit(
        self,
        *,
        auth_token: str,
        analytics_token: Optional[str] = None,
        timeout: float = 15.0,
        retries: int = 2,
        events: Optional[Iterable[ScienceEvent]] = None,
        backend: str = "auto",
    ) -> Any:
        """POST /science with the identity's headers and the auth token."""
        payload = self.payload(
            token=analytics_token if analytics_token is not None else self.analytics_token,
            events=events,
        )
        headers = self.identity.rest_headers(auth_token, json_body=True)
        return request_json(
            SCIENCE_URL,
            method="POST",
            headers=headers,
            data=compact_json(payload).encode("utf-8"),
            timeout=timeout,
            retries=retries,
            identity=self.identity,
            backend=backend,
        )


def startup_science_payload(
    identity: Identity,
    *,
    analytics_token: str = "",
    user_id: Any = "",
    metrics: Optional[RenderMetrics] = None,
    **session_kwargs: Any,
) -> dict[str, Any]:
    session = ScienceSession(
        identity,
        analytics_token=analytics_token,
        user_id=user_id,
        **session_kwargs,
    )
    session.startup_events(metrics)
    return session.payload()
