"""Coherent Discord client identity/header generator.

Profiles cover major browsers, Discord desktop channels (Electron Standard,
PTB, Canary, Development and experimental Phoenix), and mobile apps/browsers.
See README.md and https://github.com/dolfies/discord.py-self/issues/954.
"""
from .catalog import ALIASES, PROFILES, get_profile, list_profiles
from .checker import (
    DEFAULT_CHECKER_USER_AGENT,
    TokenCheckResult,
    check_token,
    checker_headers,
)
from .detect import detect_all, detect_browser_version, detect_desktop_version
from .fetch import (
    fetch_chrome_version,
    fetch_edge_version,
    fetch_firefox_version,
    fetch_identity_seed,
    fetch_info_properties,
    fetch_update_version,
    refresh_profile,
)
from .handoff import (
    HandoffError,
    HandoffResult,
    HandoffToken,
    create_handoff_token,
    exchange_handoff_token,
    handoff_identity,
)
from .identity import Identity
from .models import Profile, ProfileSpec, SessionSeed
from .properties import (
    CLIENT_MOD_BITS,
    chromium_brand_versions,
    chromium_client_hints,
    encode_super_properties,
    generate_launch_signature,
    sec_ch_ua,
)
from .providers import (
    DiscordEnvironment,
    environment_from_env,
    fetch_apex_experiments,
    fetch_cordapi_properties,
    fetch_discord_environment,
    fetch_sockets_browsers,
    fetch_sockets_build,
    fetch_sockets_scraped,
    parse_global_env,
    request_json,
)
from .render import (
    BootstrapResult,
    RenderMetrics,
    bootstrap_identity,
    fetch_render_metrics,
)
from .science import (
    ClientUUID,
    ScienceEvent,
    ScienceSession,
    startup_science_payload,
)
from .transport import (
    TLS_BACKENDS,
    TLSBackendTarget,
    TLSResponse,
    TLSSession,
    create_curl_session,
    create_http_session,
    create_tls_session,
    list_tls_backends,
    resolve_tls_backend,
    tls_backend_available,
    tls_target_for_backend,
)

__all__ = [
    "ALIASES",
    "BootstrapResult",
    "CLIENT_MOD_BITS",
    "ClientUUID",
    "DEFAULT_CHECKER_USER_AGENT",
    "DiscordEnvironment",
    "HandoffError",
    "HandoffResult",
    "HandoffToken",
    "PROFILES",
    "Identity",
    "Profile",
    "ProfileSpec",
    "RenderMetrics",
    "ScienceEvent",
    "ScienceSession",
    "SessionSeed",
    "TLS_BACKENDS",
    "TLSBackendTarget",
    "TLSResponse",
    "TLSSession",
    "TokenCheckResult",
    "bootstrap_identity",
    "check_token",
    "checker_headers",
    "chromium_brand_versions",
    "chromium_client_hints",
    "create_curl_session",
    "create_handoff_token",
    "create_http_session",
    "create_tls_session",
    "detect_all",
    "detect_browser_version",
    "detect_desktop_version",
    "encode_super_properties",
    "environment_from_env",
    "exchange_handoff_token",
    "fetch_apex_experiments",
    "fetch_chrome_version",
    "fetch_cordapi_properties",
    "fetch_discord_environment",
    "fetch_edge_version",
    "fetch_firefox_version",
    "fetch_identity_seed",
    "fetch_info_properties",
    "fetch_render_metrics",
    "fetch_sockets_browsers",
    "fetch_sockets_build",
    "fetch_sockets_scraped",
    "fetch_update_version",
    "generate_launch_signature",
    "get_profile",
    "handoff_identity",
    "list_profiles",
    "list_tls_backends",
    "parse_global_env",
    "refresh_profile",
    "request_json",
    "resolve_tls_backend",
    "sec_ch_ua",
    "startup_science_payload",
    "tls_backend_available",
    "tls_target_for_backend",
]
