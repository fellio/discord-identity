"""Command line interface for discord_identity."""
from __future__ import annotations

import argparse
import json
import sys
import uuid
from typing import Any, Optional

from .catalog import ALIASES, PROFILES, get_profile, list_profiles
from .checker import DEFAULT_CHECKER_USER_AGENT, check_token
from .detect import detect_all
from .fetch import fetch_identity_seed, refresh_profile
from .handoff import (
    HandoffError,
    create_handoff_token,
    exchange_handoff_token,
    handoff_identity,
)
from .identity import Identity
from .render import bootstrap_identity
from .science import ScienceSession
from .transport import TLS_BACKENDS, create_tls_session, resolve_tls_backend, tls_target_for_backend

REDACTED = "<REDACTED>"


def _add_identity_options(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--locale", help="locale, e.g. ja or en-US")
    parser.add_argument("--timezone", help="IANA timezone, e.g. Asia/Tokyo")
    parser.add_argument("--app-state", choices=("focused", "unfocused", "active", "inactive"))
    parser.add_argument("--device", help="mobile device identifier")
    parser.add_argument("--user-agent", help="override User-Agent")
    parser.add_argument("--client-version", help="override client_version")
    parser.add_argument("--os-version", help="override os_version")
    parser.add_argument("--os-arch", help="override os_arch")
    parser.add_argument("--build-number", type=int, help="override client_build_number")
    parser.add_argument("--browser-version", help="override browser version")
    parser.add_argument("--browser-major", type=int, help="override browser major")
    parser.add_argument("--cookies", help="Cookie header value")
    parser.add_argument("--fingerprint", help="X-Fingerprint value")
    parser.add_argument("--installation-id", help="X-Installation-ID value")
    parser.add_argument("--refresh", action="store_true", help="refresh versions from public APIs")
    parser.add_argument(
        "--tls-backend",
        choices=("auto",) + TLS_BACKENDS,
        default="auto",
        help="TLS impersonation backend (default: auto)",
    )


def _profile_overrides(args: argparse.Namespace) -> dict[str, Any]:
    overrides: dict[str, Any] = {}
    if getattr(args, "device", None):
        overrides["device"] = args.device
    if getattr(args, "user_agent", None):
        overrides["user_agent"] = args.user_agent
    if getattr(args, "client_version", None):
        overrides["client_version"] = args.client_version
    if getattr(args, "os_version", None):
        overrides["os_version"] = args.os_version
    if getattr(args, "os_arch", None):
        overrides["os_arch"] = args.os_arch
    if getattr(args, "build_number", None) is not None:
        overrides["client_build_number"] = args.build_number
    if getattr(args, "browser_version", None):
        overrides["browser_version"] = args.browser_version
        if getattr(args, "browser_major", None) is None:
            try:
                overrides["browser_major"] = int(args.browser_version.split(".")[0])
            except ValueError:
                pass
    if getattr(args, "browser_major", None) is not None:
        overrides["browser_major"] = args.browser_major
    return overrides


def _make_identity_for(profile_id: str, args: argparse.Namespace) -> Identity:
    if getattr(args, "refresh", False):
        profile = refresh_profile(profile_id)
        overrides = _profile_overrides(args)
        if overrides:
            profile = profile.with_overrides(**overrides)
    else:
        profile = get_profile(profile_id, **_profile_overrides(args))
    return Identity(
        profile,
        locale=getattr(args, "locale", None),
        timezone=getattr(args, "timezone", None),
        app_state=getattr(args, "app_state", None),
        cookies=getattr(args, "cookies", None),
        fingerprint=getattr(args, "fingerprint", None),
        installation_id=getattr(args, "installation_id", None),
    )


def _make_identity(args: argparse.Namespace) -> Identity:
    return _make_identity_for(args.profile, args)


def _require_live_confirm(
    args: argparse.Namespace, *, command: str = "handoff commands"
) -> bool:
    if getattr(args, "confirm_live", False):
        return True
    verb = "send" if command.endswith("commands") else "sends"
    print(
        f"error: {command} {verb} live Discord requests; pass --confirm-live",
        file=sys.stderr,
    )
    return False


def cmd_list(args: argparse.Namespace) -> int:
    profiles = list_profiles()
    if args.kind:
        profiles = [p for p in profiles if p.kind == args.kind]
    if args.json:
        print(json.dumps([Identity(p).describe() for p in profiles], indent=2, ensure_ascii=False))
        return 0
    for p in sorted(profiles, key=lambda x: x.id):
        flags = " [experimental]" if p.experimental else ""
        print(f"{p.id:34} {p.kind:10} {p.platform:8} {p.channel:12}{flags}")
    if ALIASES:
        print("\nAliases:")
        for alias, target in sorted(ALIASES.items()):
            print(f"  {alias:24} -> {target}")
    return 0


def cmd_show(args: argparse.Namespace) -> int:
    identity = _make_identity(args)
    data = identity.describe()
    data["super_properties"] = identity.super_properties()
    data["encoded_super_properties"] = identity.encoded_super_properties()
    data["gateway_url"] = identity.gateway_url()
    if args.json:
        print(json.dumps(data, indent=2, ensure_ascii=False))
    else:
        for key in (
            "id",
            "kind",
            "family",
            "platform",
            "channel",
            "experimental",
            "user_agent",
            "browser",
            "browser_version",
            "client_version",
            "client_build_number",
            "native_build_number",
            "os",
            "os_version",
            "tls_impersonate",
            "gateway_url",
            "notes",
        ):
            print(f"{key:22} {data.get(key)}")
        if data.get("experimental"):
            print("\nWARNING: experimental profile; verify against a capture from the real client.")
    return 0


def cmd_headers(args: argparse.Namespace) -> int:
    identity = _make_identity(args)
    token = getattr(args, "token", None)
    show_token = bool(getattr(args, "show_token", False))
    rest_token = token if show_token else (REDACTED if token else None)
    rest = identity.rest_headers(
        rest_token,
        include_cookies=True,
        include_fingerprint=False,
        json_body=args.json_body,
    )
    unauth = identity.unauthenticated_headers(include_cookies=True, json_body=False)
    identify = identity.gateway_identify(rest_token or "")
    if token and not show_token:
        identify["d"]["token"] = REDACTED
    data = {
        "profile": identity.describe(),
        "rest_headers": rest,
        "unauthenticated_headers": unauth,
        "gateway_connect_headers": identity.gateway_connect_headers(),
        "gateway_url": identity.gateway_url(),
        "gateway_identify": identify,
        "qos_heartbeat": identity.qos_heartbeat_payload(),
        "time_spent": identity.time_spent_payload(),
        "super_properties": identity.super_properties(),
        "encoded_super_properties": identity.encoded_super_properties(),
        "tls_impersonate": identity.profile.tls_impersonate,
    }
    print(json.dumps(data, indent=2, ensure_ascii=False))
    return 0


def cmd_seed(args: argparse.Namespace) -> int:
    identity = _make_identity(args)
    fetch_identity_seed(
        identity,
        login=not args.no_login,
        experiments=not args.no_experiments,
        use_curl=not args.no_curl,
        backend=args.tls_backend,
    )
    data = {
        "profile": identity.profile.id,
        "fingerprint": identity.fingerprint,
        "installation_id": identity.installation_id,
        "cookies_set": bool(identity.cookies),
    }
    if args.show_cookies:
        data["cookies"] = identity.cookies
    print(json.dumps(data, indent=2, ensure_ascii=False))
    return 0


def cmd_detect(_: argparse.Namespace) -> int:
    print(json.dumps(detect_all(), indent=2, ensure_ascii=False))
    return 0


def cmd_check(args: argparse.Namespace) -> int:
    if not _require_live_confirm(args, command="check"):
        return 2
    result = check_token(
        args.token,
        user_agent=args.user_agent,
        locale=args.locale,
        timeout=args.timeout,
    )
    if args.json:
        print(json.dumps(result.as_dict(), indent=2, ensure_ascii=False))
    elif result.ok:
        user = result.user
        print(f"status: {result.status} (ok)")
        print(f"user: {user.get('username', '')} ({user.get('id', '')})")
        if user.get("global_name"):
            print(f"global_name: {user['global_name']}")
    else:
        print(f"status: {result.status} (failed)")
        if result.error:
            print(f"error: {result.error}")
        if result.code is not None:
            print(f"code: {result.code}")
        if result.retry_after is not None:
            print(f"retry_after: {result.retry_after}")
    return 0 if result.ok else 1


def cmd_handoff_create(args: argparse.Namespace) -> int:
    if not _require_live_confirm(args):
        return 2
    identity = _make_identity(args)
    token = create_handoff_token(
        identity,
        args.token,
        key=args.key,
        backend=args.tls_backend,
        minimal_headers=args.minimal_headers,
    )
    data: dict[str, Any] = {
        "profile": identity.profile.id,
        "key": token.key,
        "handoff_token": token.handoff_token if args.show_token else REDACTED,
        "cookies_set": bool(identity.cookies),
    }
    if args.show_cookies:
        data["cookies"] = identity.cookies
    print(json.dumps(data, indent=2, ensure_ascii=False))
    return 0


def cmd_handoff_exchange(args: argparse.Namespace) -> int:
    if not _require_live_confirm(args):
        return 2
    identity = _make_identity(args)
    result = exchange_handoff_token(
        identity,
        key=args.key,
        handoff_token=args.handoff_token,
        backend=args.tls_backend,
    )
    data: dict[str, Any] = {
        "profile": identity.profile.id,
        "token": result.token if args.show_token else REDACTED,
        "user": result.user,
        "cookies_set": bool(result.cookies or identity.cookies),
    }
    if args.show_cookies:
        data["cookies"] = identity.cookies
    print(json.dumps(data, indent=2, ensure_ascii=False))
    return 0


def cmd_handoff_flow(args: argparse.Namespace) -> int:
    if not _require_live_confirm(args):
        return 2
    source_identity = _make_identity_for(args.source_profile, args)
    target_identity = _make_identity_for(args.target_profile, args)
    key = args.key or str(uuid.uuid4())
    result = handoff_identity(
        source_identity,
        target_identity,
        args.token,
        key=key,
        backend=args.tls_backend,
        source_minimal_headers=args.minimal_headers,
    )
    data: dict[str, Any] = {
        "source_profile": source_identity.profile.id,
        "target_profile": target_identity.profile.id,
        "key": key,
        "token": result.token if args.show_token else REDACTED,
        "user": result.user,
        "cookies_set": bool(result.cookies or target_identity.cookies),
    }
    if args.show_cookies:
        data["cookies"] = target_identity.cookies
    print(json.dumps(data, indent=2, ensure_ascii=False))
    return 0


def cmd_session(args: argparse.Namespace) -> int:
    identity = _make_identity(args)
    resolved = resolve_tls_backend(identity, args.tls_backend)
    target = tls_target_for_backend(identity.profile, resolved, strict=False)
    session = create_tls_session(identity, backend=resolved)
    try:
        print(
            json.dumps(
                {
                    "profile": identity.profile.id,
                    "tls_impersonate": identity.profile.tls_impersonate,
                    "backend": resolved,
                    "tls_target": target.target if target is not None else identity.profile.tls_impersonate,
                    "session": type(session).__name__,
                    "note": "Send identity.rest_headers(token, json_body=...) on each request.",
                },
                indent=2,
            )
        )
    finally:
        try:
            session.close()
        except Exception:
            pass
    return 0


def cmd_bootstrap(args: argparse.Namespace) -> int:
    result = bootstrap_identity(
        args.profile,
        refresh=not args.no_refresh,
        fetch_env=not args.no_env,
        seed=not args.no_seed,
        apex=not args.no_apex,
        render_metrics=not args.no_render,
        use_curl=not args.no_curl,
        tls_backend=args.tls_backend,
        locale=args.locale,
        timezone=args.timezone,
        app_state=args.app_state,
        cookies=args.cookies,
        fingerprint=args.fingerprint,
        installation_id=args.installation_id,
    )
    env = result.environment
    metrics = result.render_metrics
    data = {
        "profile": result.identity.describe(),
        "environment": {
            "source": env.source,
            "build_number": env.build_number,
            "version_hash": env.version_hash,
            "release_channel": env.release_channel,
            "api_version": env.api_version,
            "api_endpoint": env.api_endpoint,
            "gateway_endpoint": env.gateway_endpoint,
        },
        "identity": {
            "fingerprint_set": bool(result.identity.fingerprint),
            "installation_id": result.identity.installation_id,
            "cookies_set": bool(result.identity.cookies),
        },
        "render_metrics": (
            {
                "source": metrics.source,
                "asset_count": metrics.asset_count,
                "total_compressed_byte_size": metrics.total_compressed_byte_size,
                "js_compressed_byte_size": metrics.js_compressed_byte_size,
                "css_compressed_byte_size": metrics.css_compressed_byte_size,
                "duration_ms_since_app_opened": metrics.duration_ms_since_app_opened,
                "load_id": metrics.load_id,
            }
            if metrics is not None
            else None
        ),
        "apex_experiments": result.apex_experiments,
    }
    print(json.dumps(data, indent=2, ensure_ascii=False))
    return 0


def cmd_science(args: argparse.Namespace) -> int:
    identity = _make_identity(args)
    session = ScienceSession(
        identity,
        analytics_token=args.analytics_token or "",
        user_id=args.user_id or "",
    )
    session.startup_events()
    payload = session.payload(token=args.analytics_token or "")
    if args.token and args.submit:
        response = session.submit(
            auth_token=args.token,
            analytics_token=args.analytics_token or "",
            backend=args.tls_backend,
        )
        print(
            json.dumps(
                {
                    "submitted": True,
                    "events": len(session.events),
                    "response": response,
                },
                indent=2,
                ensure_ascii=False,
            )
        )
        return 0
    if args.analytics_token and not args.show_analytics_token:
        payload["token"] = REDACTED
    print(json.dumps(payload, indent=2, ensure_ascii=False))
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="discord_identity",
        description="Generate coherent Discord client headers/identities for token sources.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_list = sub.add_parser("list", help="list profiles")
    p_list.add_argument("--kind", choices=("web", "desktop", "mobile_app"))
    p_list.add_argument("--json", action="store_true")
    p_list.set_defaults(func=cmd_list)

    p_show = sub.add_parser("show", help="show a profile and sample identity")
    p_show.add_argument("profile")
    p_show.add_argument("--json", action="store_true")
    _add_identity_options(p_show)
    p_show.set_defaults(func=cmd_show)

    p_headers = sub.add_parser("headers", help="print REST/Gateway headers and IDENTIFY")
    p_headers.add_argument("profile")
    p_headers.add_argument("--token", help="token to place in Authorization (redacted by default)")
    p_headers.add_argument("--show-token", action="store_true", help="do not redact token")
    p_headers.add_argument("--json-body", action="store_true", help="include Content-Type: application/json")
    _add_identity_options(p_headers)
    p_headers.set_defaults(func=cmd_headers)

    p_seed = sub.add_parser("seed", help="fetch login cookies + /experiments fingerprint/installation")
    p_seed.add_argument("profile")
    p_seed.add_argument("--no-login", action="store_true")
    p_seed.add_argument("--no-experiments", action="store_true")
    p_seed.add_argument("--no-curl", action="store_true", help="use urllib instead of a TLS impersonation session")
    p_seed.add_argument("--show-cookies", action="store_true")
    _add_identity_options(p_seed)
    p_seed.set_defaults(func=cmd_seed)

    p_detect = sub.add_parser("detect", help="detect local browser/desktop versions")
    p_detect.set_defaults(func=cmd_detect)

    p_check = sub.add_parser(
        "check",
        help="check a token with minimal headers (no X-Super-Properties)",
    )
    p_check.add_argument("--token", required=True, help="token to check (never printed)")
    p_check.add_argument(
        "--user-agent",
        default=DEFAULT_CHECKER_USER_AGENT,
        help="User-Agent for the minimal checker request",
    )
    p_check.add_argument("--locale", default="en-US", help="locale for the checker headers")
    p_check.add_argument("--timeout", type=float, default=20.0)
    p_check.add_argument("--json", action="store_true", help="print JSON result")
    p_check.add_argument(
        "--confirm-live", action="store_true", help="confirm live Discord request"
    )
    p_check.set_defaults(func=cmd_check)

    p_handoff = sub.add_parser(
        "handoff", help="REST-only /auth/handoff create and exchange"
    )
    handoff_sub = p_handoff.add_subparsers(dest="handoff_command", required=True)

    p_h_create = handoff_sub.add_parser(
        "create", help="create a handoff token with the source identity"
    )
    p_h_create.add_argument("profile")
    p_h_create.add_argument("--token", required=True, help="source account token")
    p_h_create.add_argument("--key", help="handoff key (default: random UUID)")
    p_h_create.add_argument(
        "--minimal-headers",
        action="store_true",
        help="create with minimal checker headers (no X-Super-Properties)",
    )
    p_h_create.add_argument("--show-token", action="store_true", help="do not redact tokens")
    p_h_create.add_argument("--show-cookies", action="store_true")
    p_h_create.add_argument(
        "--confirm-live", action="store_true", help="confirm live Discord request"
    )
    _add_identity_options(p_h_create)
    p_h_create.set_defaults(func=cmd_handoff_create)

    p_h_exchange = handoff_sub.add_parser(
        "exchange", help="exchange a handoff token with the target identity"
    )
    p_h_exchange.add_argument("profile")
    p_h_exchange.add_argument("--key", required=True, help="handoff key")
    p_h_exchange.add_argument(
        "--handoff-token", required=True, help="handoff token from create"
    )
    p_h_exchange.add_argument(
        "--show-token", action="store_true", help="do not redact tokens"
    )
    p_h_exchange.add_argument("--show-cookies", action="store_true")
    p_h_exchange.add_argument(
        "--confirm-live", action="store_true", help="confirm live Discord request"
    )
    _add_identity_options(p_h_exchange)
    p_h_exchange.set_defaults(func=cmd_handoff_exchange)

    p_h_flow = handoff_sub.add_parser(
        "flow", help="create with source identity, then exchange with target identity"
    )
    p_h_flow.add_argument("source_profile")
    p_h_flow.add_argument("target_profile")
    p_h_flow.add_argument("--token", required=True, help="source account token")
    p_h_flow.add_argument("--key", help="handoff key (default: random UUID)")
    p_h_flow.add_argument(
        "--minimal-headers",
        action="store_true",
        help="create with minimal checker headers (no X-Super-Properties)",
    )
    p_h_flow.add_argument("--show-token", action="store_true", help="do not redact tokens")
    p_h_flow.add_argument("--show-cookies", action="store_true")
    p_h_flow.add_argument(
        "--confirm-live", action="store_true", help="confirm live Discord request"
    )
    _add_identity_options(p_h_flow)
    p_h_flow.set_defaults(func=cmd_handoff_flow)

    p_session = sub.add_parser("session", help="create a TLS-impersonation session helper")
    p_session.add_argument("profile")
    _add_identity_options(p_session)
    p_session.set_defaults(func=cmd_session)

    p_boot = sub.add_parser(
        "bootstrap", help="fetch env/cookies/fingerprint/apex and render metrics"
    )
    p_boot.add_argument("profile")
    p_boot.add_argument("--no-refresh", action="store_true")
    p_boot.add_argument("--no-env", action="store_true")
    p_boot.add_argument("--no-seed", action="store_true")
    p_boot.add_argument("--no-apex", action="store_true")
    p_boot.add_argument("--no-render", action="store_true")
    p_boot.add_argument("--no-curl", action="store_true", help="use urllib instead of a TLS impersonation session")
    _add_identity_options(p_boot)
    p_boot.set_defaults(func=cmd_bootstrap)

    p_science = sub.add_parser(
        "science", help="build Discord startup/render /science payload"
    )
    p_science.add_argument("profile")
    p_science.add_argument("--analytics-token", default="")
    p_science.add_argument("--user-id", default="")
    p_science.add_argument("--token", help="auth token for --submit")
    p_science.add_argument("--submit", action="store_true")
    p_science.add_argument("--show-analytics-token", action="store_true")
    _add_identity_options(p_science)
    p_science.set_defaults(func=cmd_science)
    return parser


def main(argv: Optional[list[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return int(args.func(args) or 0)
    except HandoffError as exc:
        print(
            json.dumps(
                {
                    "error": str(exc),
                    "status": exc.status,
                    "code": exc.code,
                    "message": exc.message,
                    "errors": exc.errors,
                },
                ensure_ascii=False,
            ),
            file=sys.stderr,
        )
        return 1
    except RuntimeError as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 1
    except KeyError as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    raise SystemExit(main())
