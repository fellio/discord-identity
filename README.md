# discord-identity

[English](README.md) | [日本語](README.ja.md)

A standalone Python library and CLI that generates **coherent Discord client identities** for browser, desktop, Phoenix, and mobile token sources.

It exists because Discord now binds an authentication token to the client identity that minted it. Using a token with a different User-Agent, client hints, `X-Super-Properties`, Gateway IDENTIFY properties, cookies, or TLS profile can invalidate the token and log out the original client session.

This project was built after the December 2026 token-invalidation reports:

- [dolfies/discord.py-self#954 — Token invalidated when client identity doesn't match where the token came from](https://github.com/dolfies/discord.py-self/issues/954)
- [dolfies/discord.py-self#952 — Cloudflare Websocket Code 1001](https://github.com/dolfies/discord.py-self/issues/952)
- [dolfies/discord.py-self#938 — Token getting revoked (4004) right after sending a DM (post-hCaptcha)](https://github.com/dolfies/discord.py-self/discussions/938)

> **Important:** A token string does not reveal which client created it. You must select the profile matching the token source. Probing a fresh token with curl, urllib, a stale User-Agent, or the wrong browser/desktop profile can kill it before the real client connects.

## Documentation

- [Japanese README](README.ja.md)
- [Public API documentation (English)](worker/README.md) / [日本語](worker/README.ja.md)
- [Verification report (English)](REPORT.md) / [日本語](REPORT.ja.md)

## Installation

Requires Python 3.10 or newer. Run from the repository root:

```bash
python3 -m pip install -e .

# Optional: curl_cffi + impit for TLS impersonation and HTTP/2
python3 -m pip install -e '.[tls]'

# Optional: install every supported TLS impersonation backend
python3 -m pip install -e '.[tls-all]'
```

## Quick start

```bash
# List all profiles
python3 -m discord_identity list

# Show one profile and a sample identity
python3 -m discord_identity show chrome-windows

# Generate REST headers, Gateway headers, IDENTIFY, OP40/OP41 payloads
python3 -m discord_identity headers chrome-windows --token "$DISCORD_TOKEN"

# Tokens are redacted by default. Use --show-token only when needed.
python3 -m discord_identity headers discord-phoenix-development-windows --token "$DISCORD_TOKEN" --show-token

# Safe token check with minimal headers (no X-Super-Properties; token is never printed)
python3 -m discord_identity check --token "$DISCORD_TOKEN" --confirm-live
python3 -m discord_identity check --token "$DISCORD_TOKEN" --confirm-live --json

# REST-only handoff (live execution requires --confirm-live; tokens are redacted by default)
python3 -m discord_identity handoff create chrome-windows --token "$DISCORD_TOKEN" --confirm-live
python3 -m discord_identity handoff exchange discord-desktop-stable-windows \
  --key "$HANDOFF_KEY" --handoff-token "$HANDOFF_TOKEN" --confirm-live
python3 -m discord_identity handoff flow chrome-windows discord-desktop-stable-windows \
  --token "$DISCORD_TOKEN" --confirm-live

# Fetch /app env, login cookies, /experiments fingerprint, apex assignments, render metrics
python3 -m discord_identity bootstrap chrome-windows

# Build a Discord startup/render /science payload
python3 -m discord_identity science chrome-windows \
  --analytics-token "$ANALYTICS_TOKEN" \
  --user-id "$USER_ID"

# Detect installed local browser/desktop versions (best effort)
python3 -m discord_identity detect

# Run tests
python3 -m unittest discover -s tests -v
```

Requirements: Python 3.10+ for the library and CLI. TLS impersonation is optional. `.[tls]` installs `curl_cffi>=0.17` and `impit>=0.15.4`; `create_tls_session(identity, backend="auto")` prefers `impit` where it supports the profile and falls back to `curl_cffi`. Other optional backends are available as `.[primp]`, `.[rnet]`, `.[wreq]`, `.[tls_client]`, or all at once with `.[tls-all]`.

## Features

### 1. Coherent identity generation

`Identity` owns one complete client session and derives everything from it:

- `client_launch_id` (UUIDv4 per launch)
- `launch_signature`
  - Web/desktop: UUIDv4 with the 12 client-mod detection bits cleared
  - Mobile app: numeric nanosecond-style signature
- `client_heartbeat_session_id` (rotates every 30 minutes)
- `client_app_state`
- `X-Super-Properties` (compact JSON, base64)
- `Sec-CH-UA`, `Sec-CH-UA-Mobile`, `Sec-CH-UA-Platform`, `Priority` where applicable
- REST headers:
  - `Accept`, `Accept-Language`, `Accept-Encoding`
  - `Origin`, `Referer`, `Sec-Fetch-Dest/Mode/Site` for browser/desktop profiles
  - `User-Agent`, `X-Discord-Locale`, `X-Discord-Timezone`
  - `X-Debug-Options: bugReporterEnabled`
  - `X-Super-Properties`
  - `X-Fingerprint` when a fingerprint is known (matches the real web client)
  - `X-Installation-ID` when an installation ID is known
  - `Cookie` for browser/desktop REST only
  - `Authorization`, optional `Content-Type`
- Gateway upgrade headers (no cookies)
- Gateway IDENTIFY:
  - `capabilities`
  - `properties` (XSP + `is_fast_connect`, `gateway_connect_reasons`, optional `installation_id`)
  - `presence`
  - `compress`
  - `client_state`
  - `qos_token`
- OP40 QoS heartbeat payload (`ver: 32` by default)
- OP41 time-spent payload
- `apply_experiments()`, `apply_apex_experiments()`, `apply_ready()` for server-issued metadata

### 2. Profile catalog (60 profiles)

#### Web browsers

| Family | Platforms | Notes |
|---|---|---|
| Chrome | windows, macos, linux, android, ios | Chrome iOS is WebKit and marked experimental |
| Brave | windows, macos, linux, android | Chrome UA, `"Brave"` brand in `Sec-CH-UA` |
| Edge | windows, macos, linux, android | `Edg/` / `EdgA/`, `Microsoft Edge` brand |
| Firefox | windows, macos, linux, android, ios | No Chromium client hints; `Alt-Used` / `TE` |
| Safari | macos, ios | No Chromium client hints; `Priority: u=3, i` |
| Opera | windows, macos, linux | `OPR/` token, `Opera` brand |
| Vivaldi | windows, macos, linux | Presents as Chrome |
| Chromium | windows, macos, linux | Chromium brand only |
| Samsung Internet | android | `SamsungBrowser/` token, Samsung Internet brand |

The `browser` field in XSP mirrors Discord's own `web.js` detection (`eh()`):

- Brave desktop → `Chrome`
- Samsung Internet → `Android Chrome`
- Chrome Android → `Android Chrome`
- Edge desktop → `Edge`
- Safari iOS → `Mobile Safari`
- Firefox Android → `Android Firefox`

#### Discord desktop

- Electron/Standard:
  - `discord-desktop-{stable,ptb,canary,development}-{windows,macos,linux}`
- Phoenix (Rust/GPUI rewrite):
  - `discord-phoenix-{stable,ptb,canary,development}-{windows,macos,linux}`

Aliases: `standard-*`, `ptb-*`, `canary-*`, `development-*`, `phoenix-*`, `desktop-stable`, `phoenix`.

#### Mobile

- `discord-android`, `discord-android-beta`, `discord-android-canary`, `discord-android-samsung`
- `discord-ios`, `discord-ipad`
- Mobile web: `chrome-android`, `safari-ios`, `samsung-internet-android`, `firefox-android`, `edge-android`

### 3. Public metadata providers

`providers.py` combines and normalizes public sources:

- `cordapi.dolfi.es`
  - `GET /api/v2/properties/web` returns a summary
  - `POST /api/v2/properties/{web|windows|mac|linux}` returns full properties
  - warm-up response: `{"message":"Resource not yet loaded; try again later","retry_after":3.0}`
  - retries 429/5xx and warm-up bodies
- `api.sockets.lol`
  - `/discord/build` — `Discord`, `DiscordPTB`, `DiscordCanary` properties; Windows-specific `os_build_revision`, `os_version_is_release`, channel-specific native/Electron builds
  - `/discord/scraped` — public `GLOBAL_ENV` values
  - `/browsers` — browser versions
- Discord update manifests
  - `https://updates.discord.com/distributions/app/manifests/latest`
  - `https://updates.discord.com/distributions/phoenix/manifests/latest`
- Browser version APIs
  - Chrome `versionhistory.googleapis.com`
  - Firefox `product-details.mozilla.org`
  - Edge `edgeupdates.microsoft.com`
  - Safari/Samsung/Opera fallback via sockets.lol
- `discord.com/app`
  - `window.GLOBAL_ENV` parsed with a balanced-brace parser
  - `BUILD_NUMBER`, `VERSION_HASH`, `RELEASE_CHANNEL`, `API_VERSION`, endpoints

HTTP responses are decoded for gzip/deflate/zstd. The urllib paths advertise only encodings that the runtime can decode.

### 4. Render/loading bootstrap

`render.py` models the real client bootstrap:

1. Refresh versions/builds.
2. Fetch `/app` `GLOBAL_ENV` and synchronize `client_build_number` / release channel.
3. Fetch login cookies and `/experiments` fingerprint/installation.
4. Fetch `/apex/experiments?surface=2`.
5. Fetch `/app` JS/CSS assets and measure `RenderMetrics`.

`RenderMetrics` maps to the `app_ui_viewed` science event fields:

- total compressed / uncompressed / transfer byte sizes
- JS and CSS compressed / uncompressed / transfer sizes
- `load_id`
- `duration_ms_since_app_opened`
- `app_hardware_acceleration_enabled`
- `screen_name`

The measurement uses a representative sample of CSS and JS assets (default up to 120) because `/app` references hundreds of chunks.

### 5. Discord `/science` startup/render events

`science.py` builds realistic startup batches:

1. `libdiscore_loaded` (omitted for Phoenix)
2. `session_start_client`
3. `app_ui_viewed`
4. `ready_payload_received`
5. `dm_list_viewed`

Each event includes:

- `client_heartbeat_session_id`, `launch_signature`, `client_app_state`
- monotonic `event_sequence_number`
- `client_track_timestamp`; `client_send_timestamp` added at payload time
- 24-byte `client_uuid` using Discord's `Client_UUID` layout
- `rendered_locale`, `accessibility_features`, `client_performance_memory`, `cpu_core_count`
- `client_rtc_state`, viewport dimensions
- `client_uuid` generation from user ID or fingerprint seed

`ScienceSession.submit()` posts to `/api/v9/science` using the identity's REST headers.

### 6. Phoenix and Development package analysis

Official packages were downloaded and inspected statically (no login, no token):

- Phoenix Development 2.0.101991 Windows x64
  - Executable: `DiscordDevelopment.exe` (PE32+ x86-64)
  - `WebSuperProperties` / `MobileSuperProperties` field lists
  - UA template: `Mozilla/5.0 (...) AppleWebKit/537.36 (KHTML, like Gecko) discord/<host> Chrome/152.0.7977.169 Electron/44.12.1 Safari/537.36`
  - embedded default host versions: `1.0.9274` / `0.0.421` / `1.0.175` (Electron fallbacks) and mobile `360.0` / `360.7`
  - header names: `Referer`, `Sec-Fetch-*`, `User-Agent`, `X-Super-Properties`, `Accept-Language`, `X-Discord-Locale`, `X-Debug-Options`, `X-Routing-Key`
  - no `Sec-CH-UA` in the Phoenix header list
  - IDENTIFY `client_state`: `highest_last_message_id`, `read_state_version`, `user_guild_settings_version`, `user_settings_version`, `private_channels_version`, `api_code_version`
  - `capabilities: 30717`
  - science event names include `session_start_client`, `app_ui_viewed`, `ready_payload_received`, `dm_list_viewed`; no `libdiscore_loaded`
  - GPUI vendor paths and `libdiscord` identity/startup/client_versions source paths are embedded
- Electron Development 1.0.1065 Windows x64
  - `app.asar` and `discord_desktop_core/core.asar` are bootstrappers only
  - Web app is loaded at runtime from `discord.com/app`
  - `build_info.json` reports version `1.0.1065`
  - web client JS confirms:
    - `X-Fingerprint` is sent on authenticated REST requests when stored
    - `/experiments` uses `X-Context-Properties: base64({"location":"Login"})`
    - QoS heartbeat is `ver: 32`
    - startup science order as above
    - `X-Routing-Key`, `X-Discord-TC`, `X-Failed-Requests` handling

### 7. REST-only handoff (`/auth/handoff` → `/auth/handoff/exchange`)

`handoff.py` implements the two-step REST-only handoff flow.

- `POST /api/v9/auth/handoff` (source identity): requires `Authorization` and JSON body `{"key": "<UUID>"}`; returns `{"handoff_token": "..."}`.
- `POST /api/v9/auth/handoff/exchange` (target identity): unauthenticated. Do not send `Authorization`; requires `Content-Type: application/json` and JSON body `{"key": "...", "handoff_token": "..."}`; returns `{"token": "...", "user": {...}}`.
- Handoff tokens are single-use and valid only from the same IP that created them (Userdoccers).
- Exchange response `Set-Cookie` (`__dcfduid` / `__sdcfduid`) is merged into the target `Identity.cookies`; cookies are also set on error responses.
- Verified unauthenticated contract:
  - invalid/missing fields → `400` / code `50035` (`TOKEN_INVALID`, `BASE_TYPE_REQUIRED`)
  - missing `Content-Type: application/json` → `400` / code `50035` (`CONTENT_TYPE_INVALID`)
  - create without/invalid `Authorization` → `401` / code `0`
  - exchange ignores an `Authorization` header
- Functions: `create_handoff_token()`, `exchange_handoff_token()`, `handoff_identity()`, `HandoffError`, `HandoffToken`, `HandoffResult`.
- CLI: `handoff create|exchange|flow`; live execution requires `--confirm-live`, and tokens/handoff tokens are redacted unless `--show-token` is passed.
- Live-verified (2026-12-21, one verification token minted with Chrome 142 Windows UA; token not stored/logged):
  - source identity was Chrome 142 Windows with the exact UA, `Sec-CH-UA` 142, and `tls_impersonate="chrome142"`.
  - `Chrome 142 → Chrome 142` REST-only handoff worked; exchanged token REST 200; source token REST 200.
  - `Chrome 142 → Desktop` (`discord-desktop-stable-windows`) REST-only handoff worked; the exchanged Desktop token reached Gateway READY (HELLO op10 heartbeat 41250, READY with user/analytics/session fields) and REST 200 at +20s/+40s; the source token stayed REST 200 at +20s/+40s. `/auth/sessions` showed a new `Discord Client` session alongside Chrome sessions.
  - Chained REST-only handoff on the same token: `Chrome 142 → Desktop → Firefox → Edge → iPhone → Android`. Every create/exchange succeeded, each new token returned `/users/@me` 200, all six tokens were still REST 200 at +20s, and `/auth/sessions` showed Firefox, Edge, Discord iOS, and Discord Android client sessions.
- Still open: long-term stability beyond 40s (chained tokens were checked to +20s), other browser/version/channel combinations, exact exchange header/cookie/fingerprint/TLS requirements (the test used fully coherent Chrome 142, Desktop, Firefox, Edge, iOS, and Android profiles), Gateway READY for every chained hop (only the Desktop hop was Gateway-verified), reuse/wrong-key/IP-mismatch/expiry errors, and behavior when source and target are on different IPs. Treat the results as verified for these profile pairs, not as a universal guarantee.
- Custom version note: `get_profile(..., browser_version=..., browser_major=...)` recomputes matching `client_hints` and `tls_impersonate` automatically. Explicit `client_hints` / `tls_impersonate` arguments are preserved, so keep them consistent with the selected version.

### 8. Cloudflare Workers API (`worker/`)

A public, **API-key-free and Discord-token-free** identity/properties API is implemented in `worker/`, intended to be used like `api.sockets.lol` / `cordapi.dolfi.es`. The docs/landing page is `https://mee.bar/` and the API base is `https://mee.bar/api`.

- Endpoints:
  - `GET /` — landing/docs page
  - `GET /api` — API information and endpoint list
  - `GET /api/v1/health`
  - `GET /api/v1/platforms` / `GET /api/v1/platforms/:platform` — OS summary and per-OS profile list (`windows`, `macos`, `linux`, `android`, `ios`; aliases such as `mac`/`osx`/`darwin`/`win`/`iphone`/`ipad` accepted)
  - `GET /api/v1/profiles` (`?kind=web|desktop|mobile_app`, `?platform=macos`, `?family=chrome`; returns `facets`; invalid filter → `400 invalid_filter`)
  - `GET /api/v1/profiles/:profile`
  - `GET /api/v1/tls/:profile` — per-backend TLS impersonation targets
  - `GET|POST /api/v1/properties/:profile` (also `/api/v2/properties/:profile`)
  - `GET|POST /api/v1/identity/:profile` (also `/api/v1/identity` with `?profile=` or body `profile`)
- Returns `properties`, `encoded`, `headers`, and `gateway` (URL, upgrade headers, IDENTIFY without token, OP40/OP41).
- Returns a `tls` object with per-backend impersonation targets (`curl_cffi`, `impit`, `primp`, `rnet`, `wreq`, `tls_client`), recommended backend/target, and default priority. Cloudflare Workers cannot change their outbound TLS fingerprint; use these targets with the local Python `create_tls_session()`.
- **Custom UA / XSP:** pass `user_agent` to derive a matching profile and recompute version, client hints, and TLS target. `xsp` / `super_properties` / `xsp_b64` override arbitrary X-Super-Properties fields (reflected in `properties`, `encoded`, headers, and IDENTIFY). Use an explicit `profile` for Brave / Vivaldi / Chromium or other UA-ambiguous cases.
- **Never handles tokens or cookies:** no `Authorization`/`Cookie` in responses; query/body fields `token`, `authorization`, `cookie(s)`, `access_token`, `handoff_token`, etc. are rejected with `400`. Handoff endpoints are intentionally not exposed on the public Worker.
- Stateless: to keep one coherent session across calls, pass back `client_launch_id`, `launch_signature`, `client_heartbeat_session_id`, `device_vendor_id`, and `initialization_timestamp`. The caller is responsible for the 30-minute heartbeat rotation.
- Profile catalog: the 60 Python profiles are exported to `src/profiles.js`; after catalog changes run `cd worker && npm run export`. All five platforms are covered (Windows 15, macOS 16, Linux 15, Android 9, iOS 5) and the landing page has a per-OS profile browser plus OS-specific examples.
- Verification: `cd worker && npm test` runs **89 tests** (all 60 profiles Python parity + all 60 UA round-trips + API/platform/UA/XSP/TLS tests).
- See `worker/README.md` for examples and limitations, and [REPORT.md](REPORT.md) for the detailed verification report.

### 9. Safe token checker (`check` / `check_token()`)

`check_token()` performs a single `GET /users/@me` with the minimal header set observed to leave a token alive: `Authorization`, `Accept`, `Accept-Language`, `User-Agent`, `X-Discord-Locale`, `X-Debug-Options`, and `Content-Type`. It deliberately omits `X-Super-Properties`, cookies, `X-Fingerprint`, client hints, and `Origin`/`Referer`/`Sec-Fetch-*`.

Why: a probe that sends `X-Super-Properties` with a mismatched `browser` field returns `200` and then invalidates the token within seconds (REST: about 5 seconds; Gateway IDENTIFY: immediately after READY). A minimal checker without `X-Super-Properties` does not trigger that check. The checker never prints or returns the token.

```bash
python3 -m discord_identity check --token "$DISCORD_TOKEN" --confirm-live
python3 -m discord_identity check --token "$DISCORD_TOKEN" --confirm-live --json
```

```python
from discord_identity import check_token

result = check_token(token)
print(result.status, result.ok, result.user.get("username"))
```

See [REPORT.md](REPORT.md) section 11 for the full condition matrix and caveats.

### 9.1 Token invalidation conditions (live-verified)

- **Only confirmed invalidation trigger:** a present `X-Super-Properties.browser` value that is not exactly the token's source browser string. Matching is case-sensitive and whitespace-sensitive; `""`, `"chrome"`, `"Chrome "`, `"Firefox"`, `"Discord Client"`, `null`, and non-strings all invalidate within seconds. A missing `browser` key is ignored, and malformed XSP is ignored.
- **Safe (did not invalidate):** UA, `Sec-CH-UA`, `browser_version`, `client_build_number`, launch ID/signature, heartbeat session ID, `browser_user_agent`, XSP `os`, IP change, cookies, fingerprint, installation ID, timezone, locale, fetch metadata, debug/context/routing headers, content-type/accept/accept-encoding, auth scheme variants, and duplicate JSON keys (last wins; only the final `browser` value matters). Minimal headers with no XSP are safe with any UA.
- **Binding is XSP `browser`, not UA:** a Firefox UA + XSP `browser="Chrome"` handoff token survived and `/auth/sessions` recorded `platform=Chrome`; changing only the XSP `browser` to `"Firefox"` invalidated it at +5s. Matching the full profile is still recommended for coherence and anti-abuse safety.
- **Gateway IDENTIFY:** only `properties.browser` matters. `properties={}` or `{"browser":"Chrome"}` reaches READY and survives; missing `properties` returns op9 INVALID_SESSION but survives; all other IDENTIFY fields and upgrade headers are optional for token survival.
- **Handoff:** create works with the source token or minimal headers; exchange mints a token bound to the target's XSP `browser` and records the target OS/platform in `/auth/sessions`. Handoff tokens are single-use, IP-bound, and short-lived (observed `TOKEN_EXPIRED` at 15s and 33s; create a fresh token immediately before exchange); exchange is rate-limited by a shared Discord resource (`429` code `40062`). Verified targets: Chrome 131 Windows, Firefox macOS, Safari macOS, Desktop Windows, Android, Phoenix stable/development Windows, Desktop macOS, Edge Windows, Chrome Android, Discord iOS, Brave Windows, Opera Windows, Samsung Internet Android, Firefox Android, Safari iOS (plus the earlier Chrome 142 Desktop/Firefox/Edge/iPhone/Android chain).
- **Remote auth:** handshake and `pending_ticket` work, but `POST /users/@me/remote-auth/finish` required the account password (`401` code `60003`) even with an Android handoff token. With the password, `POST /mfa/finish` (`mfa_type: "password"`) and `remote-auth/finish` with `X-Discord-MFA-Authorization` succeed (`204`), but the final `POST /users/@me/remote-auth/login` returns `400 captcha-required` (hCaptcha) for Desktop and Chrome identities, with and without MFA cookies/header. NoneCap (`hcaptcha`/`hcaptcha_enterprise`) solved the live challenge and returned `P1_` tokens, solver UA, and `resp_key`, but Discord rejected them: solver UA != client UA → `400` new captcha (ticket still valid for that retry); solver UA == client UA → `404` code `20042` `Invalid remote authentication ticket` (ticket invalidated). Flows that completed the MFA path kept the ticket valid for the first captcha retry; flows where `finish` returned `204` without an MFA challenge returned `404` on retry. The ticket is bound to the remote-auth WebSocket/desktop IP: proxying only the login returned `404`, while proxying both kept the ticket valid. NoneCap enterprise solves require a stable proxy exit IP; shared residential proxy/tunnel attempts still returned `400`/`404`. Cancel works (`204`).
- **One-time login:** requires an email forgot-password ticket; invalid tickets return `400` code `20049`.
- **Logout:** `POST /auth/logout` invalidates only the token used. `POST /auth/sessions/logout` requires the account password (`60003`); with MFA elevation (`/mfa/finish` + `X-Discord-MFA-Authorization`), a real handoff-session hash returns `204` and invalidates only that session's token (source stays `200`; dummy hash returns `500`).

See [REPORT.md](REPORT.md) section 12 for the full matrix, targets, and limitations.

## TLS impersonation backends

`create_tls_session(identity, backend="auto")` selects a requests-like session whose TLS/HTTP2 fingerprint matches the profile. `auto` prefers `impit` when it supports the profile, then `curl_cffi`, `wreq`, `primp`, `rnet`, and `tls_client`.

| Backend | Extra | Notes |
|---|---|---|
| `curl_cffi` | `.[tls]` | Default fallback with the broadest catalog coverage (Chrome, Firefox, Safari, Android, iOS, Desktop). |
| `impit` | `.[tls]` / `.[impit]` | Apify's Rust impersonation client. Preferred by `auto` for supported Chrome/Firefox desktop and iOS web profiles; supports HTTP/3. |
| `primp` | `.[primp]` | Rust client with Chrome/Edge/Firefox/Safari/Opera profiles plus OS overrides. |
| `rnet` | `.[rnet]` | Rust client with Chrome/Edge/Firefox/Safari/Opera/OkHttp profiles (older version set). |
| `wreq` | `.[wreq]` | Rust client with high-fidelity Chrome/Edge/Firefox/Safari/Opera/OkHttp profiles. |
| `tls_client` | `.[tls_client]` | Go uTLS client with Chrome/Brave/Firefox/Safari/Opera/OkHttp identifiers. |

```python
from discord_identity import create_tls_session, resolve_tls_backend

backend = resolve_tls_backend(identity, "auto")
session = create_tls_session(identity, backend="auto")
# Or force one engine:
session = create_tls_session(identity, backend="impit")
```

The CLI accepts `--tls-backend {auto,curl_cffi,impit,primp,rnet,wreq,tls_client}` on `session`, `handoff`, `seed`, `bootstrap`, and `science`. Handoff, identity seeding, `/apex/experiments`, `/science` submission, and `/app` bootstrap use the selected backend when available and fall back to urllib only for `auto`.

> **No impersonation client can guarantee zero detection.** TLS/JA3/JA4 is only one signal. Keep UA, client hints, `X-Super-Properties`, cookies, Gateway IDENTIFY, IP, and request behavior coherent; avoid mixing a profile with a different backend target or identity.

## Python API

```python
from discord_identity import (
    Identity,
    get_profile,
    bootstrap_identity,
    ScienceSession,
    RenderMetrics,
    create_tls_session,
)

identity = Identity(
    get_profile("chrome-windows"),
    locale="ja",
    timezone="Asia/Tokyo",
    cookies="__dcfduid=...; __sdcfduid=...",
    fingerprint="...",
    installation_id="...",
)

headers = identity.rest_headers(token, json_body=True)
gateway_headers = identity.gateway_connect_headers()
gateway_url = identity.gateway_url()
identify = identity.gateway_identify(token)

# TLS-impersonating session (auto: impit if available, otherwise curl_cffi)
session = create_tls_session(identity)

# Live bootstrap
result = bootstrap_identity("chrome-windows")
print(result.environment.build_number)
print(result.render_metrics.total_compressed_byte_size)

# Science startup payload
science = ScienceSession(
    result.identity,
    analytics_token="...",
    user_id="...",
)
science.startup_events(result.render_metrics)
payload = science.payload()
```

### READY metadata

Recent `/experiments` responses may omit `installation`. After Gateway READY, persist metadata with:

```python
identity.apply_ready(ready_payload)
```

This stores:

- `analytics_token`
- `user.id`
- `session_id`
- `apex_experiments.installation` / `installation`

`ScienceSession` automatically uses the stored analytics token and user ID when present.

### Handoff

```python
from discord_identity import Identity, get_profile, handoff_identity

source = Identity(get_profile("chrome-windows"), cookies="...", fingerprint="...")
target = Identity(get_profile("discord-desktop-stable-windows"))
result = handoff_identity(source, target, token)
print(result.user, bool(result.cookies))
```

`handoff_identity()` creates the handoff with the source identity and exchanges it with the target identity. Only run live token verification with a disposable account and explicit approval. When overriding a browser version on an existing profile, `get_profile()` recomputes matching `client_hints` and `tls_impersonate`; explicit overrides are preserved.

### Safe token check

```python
from discord_identity import check_token, checker_headers

headers = checker_headers(token)
result = check_token(token)
print(result.status, result.ok, result.user.get("username"))
```

`checker_headers()` returns only `Authorization`, `Accept`, `Accept-Language`, `User-Agent`, `X-Discord-Locale`, `X-Debug-Options`, and `Content-Type`. It does not include `X-Super-Properties`, so it cannot trigger the XSP `browser` mismatch invalidation. `check_token()` returns a `TokenCheckResult` and never stores or prints the token.

## Stability rules and known pitfalls

1. **Use the matching profile.**
   - Chrome token → `chrome-*`
   - Brave token → `brave-*`
   - Edge token → `edge-*`
   - Firefox token → `firefox-*`
   - Safari token → `safari-*`
   - Discord desktop token → `discord-desktop-*`
   - Phoenix token → `discord-phoenix-*`
   - Android app token → `discord-android*`
   - iOS app token → `discord-ios*`
2. **Do not probe a fresh token with another client's full identity.** A mismatched `X-Super-Properties` `browser` field (including an empty string) invalidates the token within seconds even though the probe returns `200`. A minimal checker without `X-Super-Properties` (see `check_token()`) did not invalidate the token in testing; UA, client-hints, browser-version, build-number, launch-signature, and XSP `os` mismatches alone did not either. Never send a mismatched XSP `browser`.
3. **Do not mix desktop tokens and web identities.**
4. **Mobile version codes matter.**
   - Android UA and `client_build_number` must both equal the versionCode (e.g. `316011`).
   - iOS UA build number and `client_build_number` must match the app build.
5. **Phoenix is verified but experimental.**
   - UA, XSP field order, client_state, capabilities are verified from the 2.0.101991 binary.
   - Runtime host version and installation values may need overrides.
6. **TLS/HTTP2 matters.**
   - Use `create_tls_session(identity, backend="auto")` (or a specific backend) and `identity.profile.tls_impersonate`.
   - Standard Python TLS under a Chrome/Brave UA can be flagged even with perfect headers.
7. **Heartbeat rotation.**
   - Call `identity.rotate_heartbeat_if_needed()` or refresh headers after 30 minutes.
8. **Version refresh.**
   - Long-running clients should call `refresh_profile()` and `fetch_identity_seed()` periodically.
9. **Header encoding.**
   - urllib does not auto-decompress; this library handles gzip/deflate/zstd and only advertises decodable encodings.
10. **Rate limits.**
    - `request_json()` honors `retry_after` / `Retry-After` for 429 and retries warm-up/5xx responses.
11. **Token safety in CLI.**
    - `headers` redacts `Authorization` and IDENTIFY token by default.
    - `science` redacts the analytics token by default.
    - `check` never prints the token.
12. **No authenticated tests by default.**
    - Never run live token tests unless explicitly requested and constrained.
13. **Use the minimal checker for safe validation.**
    - `check_token()` / `check` sends no `X-Super-Properties`, cookies, fingerprint, client hints, or browser fetch metadata.
    - A full-identity probe must use the exact source profile; a mismatched XSP `browser` is the confirmed invalidation trigger.

## Related GitHub issues and error reports

| Issue / PR | Relevance |
|---|---|
| [discord.py-self#954](https://github.com/dolfies/discord.py-self/issues/954) | Core report: token invalidated when client identity does not match source. Brave/Chrome/Firefox/Desktop mismatch tests, probe warning, required UA/Sec-CH-UA/XSP/cookies/Gateway/IDENTIFY fields, OP40/OP41. |
| [discord.py-self#952](https://github.com/dolfies/discord.py-self/issues/952) | `1001 → 4003 → 4004 → 401` Cloudflare WebSocket/session invalidation report. |
| [discord.py-self#938](https://github.com/dolfies/discord.py-self/discussions/938) | Older 4004-after-hCaptcha discussion; maintainer note about public CAPTCHA solver quality. |
| [discord.py-self#951](https://github.com/dolfies/discord.py-self/issues/951) | New TLS fingerprints / fingerprinting discussion. |
| [discord.py-self#766](https://github.com/dolfies/discord.py-self/issues/766) | cordapi.dolfi.es outage and fallback fragility. |
| [discord.py-self#500](https://github.com/dolfies/discord.py-self/issues/500) | Historical TLS fingerprinting issue. |
| [Copycord commit ba5a41b](https://github.com/Copycord/Copycord/commit/ba5a41bcbdcb4304b5dab48d23b14ae27ee33586) | Match real web client: IDENTIFY capabilities `1767421`, compact JSON, READY timing, curl_cffi 0.17.1. |
| [RustCord PR #320](https://github.com/VRonGitHub/RustCord/pull/320) | Fresh logins dying after first API request; TLS/HTTP2 fingerprinting with BoringSSL/wreq. |
| [RustCord PR #194](https://github.com/VRonGitHub/RustCord/pull/194) | Login sessions ended; language/timezone and invalid-session handling. |
| [RustCord #153](https://github.com/VRonGitHub/RustCord/issues/153) | 401 unauthorized / client identity differences. |
| [discord-userdoccers #627](https://github.com/discord-userdoccers/discord-userdoccers/issues/627) | QoS token / OP40/OP41 research. |
| [discord-userdoccers #629](https://github.com/discord-userdoccers/discord-userdoccers/pull/629) | QoS token protobuf documentation. |
| [discord-api-docs #8339](https://github.com/discord/discord-api-docs/issues/8339) | Update manifest Linux platform handling. |
| [discord-api-docs #5890](https://github.com/discord/discord-api-docs/issues/5890) | Samsung Galaxy Store `samsungRelease` client deprecation. |
| [Discord Userdoccers Reference](https://docs.discord.foundation/reference) | Client properties, launch signature, mobile examples, release channels. |
| [Discord Userdoccers Authentication](https://docs.discord.foundation/authentication) | Fingerprints, sessions, session client info. |
| [Discord Userdoccers Experiments](https://docs.discord.foundation/topics/experiments) | Fingerprints, installations, Apex experiments. |
| [Discord Userdoccers CAPTCHA](https://docs.discord.foundation/topics/captcha-handling) | CAPTCHA headers and hCaptcha Enterprise fields. |
| [ListeningKit systems map](https://log.listeningkit.com/docs/howItWorks/platforms/discord/systems) | Captured startup/IDENTIFY/OP40/OP41/session behavior. |
| [project-phoenix anti-abuse parity](https://github.com/RoxasYTB/project-phoenix/blob/main/docs/ANTI_ABUSE_PARITY.md) | Unofficial parity notes; header order, cookies, WebSocket handshake, experiments context. |
| [Probabilities/Discord-Api](https://github.com/Probabilities/Discord-Api) | sockets.lol endpoint documentation (server code not public). |
| [Clypus/phoenix-selfbot](https://github.com/Clypus/phoenix-selfbot) | Phoenix/desktop extracted identity reference; cross-checked against binary. |
| [Vendicated/DiscordPhoenixPatcher](https://github.com/Vendicated/DiscordPhoenixPatcher) | Phoenix distribution/manifest and patching details. |
| [sunbird-tools/sunbird](https://github.com/sunbird-tools/sunbird) | Phoenix binary/source-location and host metadata research. |
| [Masterain98/discord-quest-helper](https://github.com/Masterain98/discord-quest-helper) | Desktop super-properties CDP/fallback research. |
| [sparklost/endcord](https://github.com/sparklost/endcord) | Desktop client properties reference. |

### Additional referenced reports

- RustCord reports referenced by PR #320: [#37](https://github.com/VRonGitHub/RustCord/issues/37), [#75](https://github.com/VRonGitHub/RustCord/issues/75), [#84](https://github.com/VRonGitHub/RustCord/issues/84), [#86](https://github.com/VRonGitHub/RustCord/issues/86), [#90](https://github.com/VRonGitHub/RustCord/issues/90), [#153](https://github.com/VRonGitHub/RustCord/issues/153), [#283](https://github.com/VRonGitHub/RustCord/issues/283), [#284](https://github.com/VRonGitHub/RustCord/issues/284), [#301](https://github.com/VRonGitHub/RustCord/issues/301), [#307](https://github.com/VRonGitHub/RustCord/issues/307) — fresh logins dying with 4004/401 or after the first API request.
- [Copycord PR #248 / commit ba5a41b](https://github.com/Copycord/Copycord/commit/ba5a41bcbdcb4304b5dab48d23b14ae27ee33586) — IDENTIFY capabilities, compact JSON, READY timing, curl_cffi update.
- [Copycord PR #249](https://github.com/Copycord/Copycord/pull/249) — moving token requests onto the Chrome-impersonating HTTP client/proxy.
- [discord.py-self #954 comments](https://github.com/dolfies/discord.py-self/issues/954) — aamiaa's API tests (changing XSP `browser` or XSP `os` + IP together invalidated tokens; UA/Sec-CH-UA/cookies/launch signature/session/build/browser version changes alone did not in that API-only test), assert34's identity-matching/one-time-login/JS-query suggestions, and the warning not to logout the browser/app that minted the token.
- [discord.py-self #939](https://github.com/dolfies/discord.py-self/pull/939) — info API timeout/fallback work referenced during desktop identity research.

### Error signatures

| Signal | Meaning |
|---|---|
| WS close `1001` | Cloudflare terminated WebSocket (fingerprint/identity mismatch at upgrade). |
| WS close `4003` | Session invalidated. |
| WS close `4004` | Authentication failed / token rejected. Terminal; do not reconnect. |
| REST `401` | Token dead; source session may also be logged out. |
| REST `429` with `retry_after` | Wait the specified time, then retry the same request. |
| cordapi warm-up | `{"message":"Resource not yet loaded; try again later","retry_after":3.0}` — retry after delay. |
| `UnicodeDecodeError` on compressed body | urllib returned gzip/deflate/zstd bytes without decoding; fixed by `decode_body()`/`read_urllib_body()`. |

## Verification summary

Unit tests and public bootstrap checks use no Discord user token. The handoff E2E checks below used disposable verification tokens only.

- `python3 -m unittest discover -s tests -v`: **70 tests passed**
- `cd worker && npm test`: **89 tests passed** (all 60 profiles Python parity + UA round-trip + API/UA/XSP/TLS tests)
- 9-token Chrome 142 matrix (all same UA): 8/9 source tokens alive; all 8 live accounts completed same-profile / 5-hop handoff chains; source Gateway READY 8/8. Edge/Android target Gateway `op9` and `/auth/handoff/exchange` `429` (`retry_after` ~3595.758s) are documented in [REPORT.md](REPORT.md).
- Follow-up after the rate limit reset (same Chrome 142 tokens): T1–T9 all REST 200; fresh direct Edge and Android handoffs both reached Gateway READY; Edge/Android targets and sources returned REST 200 at +20s/+60s; handoff token reuse returned `429` (`retry_after` 1.451s, then 3596.615s), not `400 TOKEN_INVALID`.
- Live arbitrary UA/XSP API verification on `https://mee.bar/api`: **981 checks, 0 failures** (60 explicit profiles, 27 derived profiles, 10 custom UAs, XSP overrides, token/cookie rejection).
- TLS backend verification: `curl_cffi`, `impit`, `primp`, `rnet`, `wreq`, and `tls_client` all completed HTTP/2 requests; Chrome 142 matched JA4 `t13d1516h2_8daaf6152771_d8a2da3f94cd` across the backends; `bootstrap_identity()` with `impit` succeeded.
- Chrome version drift verification (2026-12-21): Chrome 142 tokens used with Chrome 143/149 identities and a handoff-minted Chrome 148 token used with Chrome 149 identity all returned REST 200 and Gateway READY; exact source/target identities remained REST 200 at +10s. Re-running the same matrix with `impit` TLS impersonation gave the same result (note Chrome 148/149 map to `chrome142` under `impit`). Details in [REPORT.md](REPORT.md).
- Token invalidation condition verification (2026-12-23): a Chrome 159 macOS token survived a minimal Chrome 131 Windows checker without `X-Super-Properties`; controlled handoff-token probes showed XSP `browser` mismatch (including `""`) invalidates within seconds (REST returns 200 first; Gateway IDENTIFY returns READY first), while UA/client-hints/version/build/launch-signature/XSP `os`/IP-only mismatches did not. Details in [REPORT.md](REPORT.md) section 11.
- Exhaustive invalidation/workaround verification (2026-12-23/24): XSP `browser` exact-match rule confirmed across Chrome, Firefox, Safari, Desktop, Phoenix, Edge, Brave, Opera, Samsung Internet, Android, and iOS handoff tokens (case/whitespace/non-string/null/empty invalidate; missing/malformed XSP ignored; duplicate keys last-wins); minimal headers survived with 20+ UAs; Gateway IDENTIFY only checks `properties.browser`; REST endpoints/header/auth variants survived; handoff targets Chrome 131 Windows, Firefox macOS, Safari macOS, Desktop Windows, Android, Phoenix stable/development Windows, Desktop macOS, Edge Windows, Chrome Android, Discord iOS, Brave Windows, Opera Windows, Samsung Internet Android, Firefox Android, and Safari iOS verified with REST + Gateway READY + session `client_info`; hybrid Firefox UA + XSP `browser="Chrome"` survived and recorded `platform=Chrome`, confirming the binding is XSP `browser` not UA; handoff tokens are single-use, IP-bound, short-lived (observed `TOKEN_EXPIRED` at 15s/33s), and exchange is shared-resource rate-limited (`40062`); remote auth finish requires the account password (`60003`) even with an Android handoff token; with the password, `/mfa/finish` and `remote-auth/finish` succeed (204) but the final `remote-auth/login` is blocked by hCaptcha (`400 captcha-required`); NoneCap solved the challenge but Discord rejected the tokens (solver UA mismatch → `400` new captcha; solver UA match → `404` `20042` invalid ticket); one-time login requires an email ticket (`20049`); `POST /auth/logout` invalidates only that token; `POST /auth/sessions/logout` requires the password and a real handoff-session hash returns `204` (source stays `200`). Details in [REPORT.md](REPORT.md) section 12.
- `cordapi.dolfi.es` GET/POST: build 698700, full properties returned
- `api.sockets.lol/discord/build`, `/discord/scraped`, `/browsers`: success
- Web bootstrap:
  - `/app` env: build `698700`, hash `9e6c9ddb6c77fee094f9c05eacd8ee93b2e03a8c`
  - cookies + fingerprint: success
  - render metrics: 120 assets, compressed 5,015,045 bytes / uncompressed 18,472,419 bytes
  - science startup: 5 events
  - Gateway HELLO (op 10, heartbeat interval 41250): success without sending IDENTIFY/token
- Phoenix Development:
  - version `2.0.101991`
  - verified UA / XSP / capabilities 30717 / client_state
  - cookies + fingerprint: success
  - science startup: 4 events (no `libdiscore_loaded`)
- Electron Development:
  - version `1.0.1065`, Electron `44.13.2`, native `101988`, build `698700`
  - cookies + fingerprint: success
- Handoff unauthenticated probes (2026-12-21, no token):
  - `/auth/handoff/exchange`: invalid token → `400`/`50035` `TOKEN_INVALID`; missing fields → `BASE_TYPE_REQUIRED`; missing Content-Type → `CONTENT_TYPE_INVALID`
  - `/auth/handoff`: unauthenticated/invalid `Authorization` → `401`/`0`
  - exchange responses set `__dcfduid`/`__sdcfduid` cookies even on errors; exchange ignores an invalid `Authorization` header
- Handoff authenticated E2E (2026-12-21, Chrome 142 verification token; token not stored/logged):
  - Chrome 142 source identity (exact UA, `Sec-CH-UA` 142, `tls_impersonate="chrome142"`) → `/users/@me` 200
  - `Chrome 142 → Chrome 142` handoff: create/exchange success, exchanged token REST 200, source token REST 200
  - `Chrome 142 → Desktop` handoff: create/exchange success, Desktop token REST 200, Gateway READY (op10 heartbeat 41250), Desktop/source REST 200 at +20s/+40s
  - Chain `Chrome 142 → Desktop → Firefox → Edge → iPhone → Android`: every create/exchange succeeded, each new token REST 200, all six tokens REST 200 at +20s
  - `/auth/sessions` showed new `Discord Client`, Firefox, Edge, Discord iOS, and Discord Android sessions

General authenticated E2E (token login, IDENTIFY, authenticated REST outside the handoff test) was **not** performed; no credential search was performed.

## Unverified hypotheses and future work

These are **unconfirmed possibilities**, not verified behavior. Do not present them as working fixes and do not test them with a valuable token.

- **Chrome → Desktop via handoff:** On 2026-12-21, REST-only handoff from a Chrome 142 Windows token to `discord-desktop-stable-windows` was live-verified: create with the exact Chrome 142 identity, exchange with a Desktop identity, new Desktop token REST 200 and Gateway READY, source token still 200 at +40s, and `/auth/sessions` showed a new Discord Client session. A follow-up chain `Chrome 142 → Desktop → Firefox → Edge → iPhone → Android` also succeeded at every hop, with all six tokens REST 200 at +20s and target-platform sessions in `/auth/sessions`. This contradicts an earlier observation that Chrome-origin handoff tokens always expired; those failures may have been caused by an identity mismatch (UA/client hints/XSP/TLS). Only one token/account was tested, so do not treat this as universal. For other combinations, use a disposable account/token, preserve the source client's exact headers for creation, and require Gateway READY + authenticated REST + source-session survival before treating the flow as viable.
- **Desktop-channel identity freshness:** Whether Discord accepts small differences in `os_version`, `os_build_revision`, `native_build_number`, or `browser_version` across a long-running session is not fully established; the library currently refreshes and matches all fields conservatively.
- **`X-Routing-Key` / `X-Discord-TC`:** Optional headers observed in client code are not currently generated by default. Their server-side significance is unknown.
- **Phoenix runtime values:** Runtime host version and installation-specific values may differ from the static binary/manifest defaults and should be captured from a real Phoenix session if possible.
- **Authenticated E2E:** Outside the 2026-12-21 handoff test (verification token), real-token login, IDENTIFY, and authenticated REST tests have not been run in this project; no token was stored.

## Known limitations

- `cordapi.dolfi.es` server source is not public; behavior was derived from live GET/POST responses and `discord.py-self` usage.
- `api.sockets.lol` server source is not public; the public `Probabilities/Discord-Api` repository contains documentation only.
- cordapi and sockets.lol can temporarily disagree on versions/builds. Desktop refresh combines cordapi + manifest + sockets and prefers current stable data.
- Phoenix runtime host version and installation-specific values may differ from the manifest/static defaults; override them from a real capture when needed.
- Mobile app version/build defaults are examples; supply the exact source version/build/device for a real mobile token.
- `/experiments` currently may not return `installation`; use `/apex/experiments` and READY metadata.
- Safari web properties from cordapi can contain mojibake; use sockets `/browsers`/local detection and override versions.
- `fetch_render_metrics()` measures a representative subset of assets, not every chunk in `/app`.
- Handoff is live-verified for one Chrome 142 → Desktop pair (REST 200, Gateway READY, source session alive at +40s). Other browsers/versions/channels, longer-term stability, and IP mismatch remain unverified. The `handoff` CLI requires `--confirm-live` to avoid accidental live requests.
- Explicit `client_hints` / `tls_impersonate` overrides are used as provided; keep them consistent with the selected browser version.
- The library does not automate login or token extraction. It only generates coherent client identity/header/telemetry data.

## Development

```bash
python3 -m compileall -q .
python3 -m unittest discover -s tests -v
```

Project layout:

```text
discord_identity/
├── __init__.py
├── models.py        Profile / locale helpers
├── properties.py    XSP / Sec-CH-UA / launch_signature / GREASE
├── catalog.py       profile catalog and fallback versions
├── identity.py      Identity (REST / Gateway / IDENTIFY / session rotation)
├── fetch.py         info API / manifests / versions / experiments seed
├── providers.py     cordapi / sockets.lol / GLOBAL_ENV / apex / retry-aware HTTP
├── render.py        /app asset measurement and bootstrap
├── science.py       Discord startup/render /science events
├── detect.py        local browser/desktop detection
├── transport.py     TLS impersonation backends (curl_cffi/impit/primp/rnet/wreq/tls_client)
├── handoff.py       REST-only /auth/handoff create/exchange, error handling, cookie capture
└── cli.py           CLI
tests/
├── test_identity.py
├── test_research.py
├── test_transport.py
└── test_handoff.py
worker/
├── src/index.js     public token-free API routes / validation / CORS
├── src/identity.js  JS Identity: REST/Gateway headers, IDENTIFY, OP40/OP41
├── src/properties.js XSP, client hints, launch signatures, locale helpers
├── src/profiles.js  generated from Python catalog
├── scripts/export_data.py  Python -> profiles.js + fixtures
├── test/            Node API tests + Python parity fixtures
├── wrangler.jsonc   Workers config
├── README.md        API documentation (English)
└── README.ja.md     API documentation (Japanese)
```

## Research notes and implementation history

This section records the work that led to the current implementation, including failed attempts and fixes, so future readers do not have to rediscover the same Discord behavior.

### A. Origin

This project grew out of debugging Discord token invalidation when the client identity did not match the token source:

- Chrome-origin tokens were used with Desktop headers; Gateway closed with `4004` and REST returned `401`, often invalidating the source session.
- Earlier REST-only `/auth/handoff` → `/auth/handoff/exchange` experiments with mixed identities produced unstable results; a Desktop token with a consistent `discord.py-self` Desktop context worked reliably.
- The decisive finding came from `discord.py-self#954`: Discord invalidates tokens whose client identity does not match the token's source client.

This library was therefore built as a standalone, reusable identity generator so identity logic does not need to be embedded in another client.

### B. Issue #954 findings that drove the design

The core report ([#954](https://github.com/dolfies/discord.py-self/issues/954)) described:

- Token invalidation shortly after login when the client identity differs from the token source.
- Sequence `1001 → 4003 → 4004`, then `401` on `/users/@me`.
- Fresh-token tests on Dec 18–19, 2026:
  - Brave 159 token + Chrome 160 identity → token dies in seconds; Brave session logs out.
  - Discord Desktop 1.0.9275 (Electron 44.13.2, Chromium 152.0.7977.169, native 101989) + Chrome web identity → same.
  - Chrome 160 token + Chrome 160 REST/Gateway → works.
  - Firefox token presented as Chrome → killed.
  - Probing a fresh token with urllib/curl or a stale hardcoded UA can invalidate it before the bot connects.
- Required identity components:
  - Correct User-Agent and `Sec-CH-UA` for the source client.
  - Matching `X-Super-Properties` and Gateway IDENTIFY `properties`, including `launch_signature`, `client_heartbeat_session_id` (30-minute rotation), `client_app_state`, current `client_build_number`.
  - Desktop additionally needs `client_version`, `native_build_number`, `os_build_revision`, etc.
  - Login-page cookies (`__dcfduid`, `__sdcfduid`) on REST, never on Gateway.
  - Gateway upgrade headers matching REST (UA, `Sec-CH-UA`, Origin, Accept-Language, Sec-Fetch-*).
  - IDENTIFY with `capabilities: 1767421`, `client_state`, `qos_token`, `compress` matching transport, plus OP40/OP41.
  - Do not logout the browser/app that minted the token.

Issue comments also contributed:

- `assert34` proposed configurable identity profiles, one-time login (`/auth/forgot` + `/auth/one-time-login`), and a JS-console query to capture real client identity.
- `aamiaa` reported API-only tests where changing XSP `browser` invalidated a token, changing XSP `os` + IP together invalidated it, but changing UA/Sec-CH-UA/Cookies/launch signature/session/build/browser version alone did not. Those were API-only results; this library still matches every field and Gateway behavior for safety.
- Related reports: #952 (`1001 → 4003 → 4004`), #938 (4004 after hCaptcha), #951 (new TLS fingerprints), #766 (cordapi outage), #500 (historical TLS fingerprinting).
- Copycord commit `ba5a41b` confirmed web IDENTIFY capabilities `1767421`, compact JSON, READY timing, and curl_cffi 0.17.1.
- RustCord PR #320/#194 and related reports documented fresh-login death after the first API request, TLS/HTTP2 fingerprinting, and source-identity mismatch.

### C. Provider and client-internals investigation

#### cordapi.dolfi.es

Actual GET probes:

- `/` — static HTML with only `/static/style.css` and `/static/logo.png`; no client JS or server source.
- `/api/v2` — `{"latest":true,"deprecated":false}`.
- `GET /api/v2/properties/web` — compact summary (`client`, `browser`).
- `POST /api/v2/properties/{web|windows|mac|linux}` — full `properties`, `encoded`, `extra_gateway_properties`, `metadata`.
- Warm-up response: `{"message":"Resource not yet loaded; try again later","retry_after":3.0}`.
- Validation: `browser=brave` is rejected; accepted values are `chrome`, `firefox`, `safari`, `edge`.
- `browser=edge` can return a warm-up body.
- Safari web properties returned a corrupted/mojibake UA in one probe, so cordapi Safari UA is not trusted.

#### api.sockets.lol

- Public repo `Probabilities/Discord-Api` contains documentation only, not the server implementation.
- `/discord/build`:
  - top-level `build`, `mobileBuild`, `clients`.
  - clients: `Discord` (stable), `DiscordPTB`, `DiscordCanary`, each with `encoded` and `decoded`.
  - decoded includes `os_build_revision`, `os_version_is_release`, `native_build_number`, `browser_version`, Electron/Chromium UA details, and channel-specific build numbers.
- `/discord/scraped`: public `GLOBAL_ENV`-style values (`BUILD_NUMBER`, `VERSION_HASH`, `RELEASE_CHANNEL`, endpoints).
- `/browsers`: Chrome, Edge, Firefox, Safari, Chrome Android, Safari iOS, Firefox Android, Samsung Internet, Opera versions.
- Observed mismatch: cordapi reported Chrome 160 while sockets `/browsers` reported Chrome 159; Chrome's official version API reported 160.0.8195.45. The code treats cordapi + manifests as primary and uses sockets for channel-specific/native/fallback fields.

#### Discord web startup

- `/app` serves `window.GLOBAL_ENV = {...}</script>` (no trailing semicolon) containing `BUILD_NUMBER`, `VERSION_HASH`, `RELEASE_CHANNEL`, `API_VERSION`, endpoints, and nested objects plus `Date.now()`.
- `/login` sets Cloudflare cookies used on REST.
- `/experiments?with_guild_experiments=true` returns `fingerprint`, `assignments`, `guild_experiments`; in current responses it may omit `installation`.
- `/apex/experiments?surface=2` returns `assignments` and sometimes `installation`; READY may carry `apex_experiments.installation`.
- Real web JS shows:
  - Browser detection `eh()` (used for XSP `browser`).
  - Desktop XSP construction (OS, release channel, client version, os_version/os_sdk_version, os_version_is_release, arch, client_launch_id, ...).
  - REST interceptor sets `X-Fingerprint` whenever a fingerprint is stored, including authenticated requests.
  - `X-Context-Properties` is base64 JSON when context is set; experiments uses `{"location":"Login"}`.
  - Optional headers `X-Routing-Key`, `X-Discord-TC`, `X-Failed-Requests`.
  - QoS heartbeat uses `ver: 32`.
  - Startup science events and `app_ui_viewed` resource-size fields.
  - `client_uuid` uses the 24-byte layout (seed low/high, random prefix, creation time low/high, sequence).

#### Phoenix Development 2.0.101991 package

Static analysis of the Phoenix Development 2.0.101991 `DiscordDevelopment.exe`:

- Rust/GPUI native binary; embedded GPUI vendor paths and `libdiscord` paths (`crates/identity/src/startup.rs`, `client_versions.rs`).
- UA template strings in binary:
  `Mozilla/5.0 (` + platform token + `) AppleWebKit/537.36 (KHTML, like Gecko) discord/` + host + ` Chrome/152.0.7977.169 Electron/44.12.1 Safari/537.36`.
- Binary embeds Electron fallback host versions `1.0.9274`, `0.0.421`, `1.0.175` and mobile `360.0`, `360.7`; current Phoenix Development manifest host version is `2.0.101991`.
- `WebSuperProperties` field list confirmed (see the Phoenix section above).
- Header-name string block confirms `Referer`, `Sec-Fetch-*`, `User-Agent`, `X-Super-Properties`, `Accept-Language`, `X-Discord-Locale`, `X-Debug-Options`, `X-Routing-Key`; no `Sec-CH-UA`.
- IDENTIFY field names confirm `capabilities`, `properties`, `presence`, `compress`, `client_state`, `qos_token` and extra `client_state` keys.
- Science event names present: `session_start_client`, `app_ui_viewed`, `ready_payload_received`, `dm_list_viewed`; `libdiscore_loaded` is absent.
- `capabilities` value `30717` is used by Phoenix profiles; exact runtime value may change by build.

#### Electron Development 1.0.1065 package

- `app.asar` contains `bundle.js` (bootstrapper), `splash`, `package.json`, data; `discord_desktop_core/core.asar` is also a bootstrapper. The web UI is loaded at runtime from `discord.com/app`.
- `build_info.json`: releaseChannel `development`, version `1.0.1065`, sentryDist `development-win-x64`.
- `resources/bootstrap/manifest.json` lists native modules (all version 0 at bootstrap stage).
- `discord_desktop_core` module was downloaded separately (504 KiB compressed) and inspected (`core_files/bundle.js`, `mainScreenPreload.js`); it did not contain the web identity code because that lives in the web app fetched from `/app`.

### D. Implementation details by module

- `models.py`: frozen `Profile` dataclass with all static client fields, extra properties, gateway client_state, flags (`uses_cookies`, `uses_client_hints`, etc.), `with_overrides()`, locale/accept-language/Discord-locale helpers.
- `properties.py`:
  - `generate_launch_signature()` masks the 12 client-mod bits (`CLIENT_MOD_BITS`).
  - `generate_mobile_launch_signature()` uses nanosecond-style decimal string.
  - `chromium_brand_versions()` / `sec_ch_ua()` reproduce Chromium's deterministic GREASE brand ordering.
  - `chromium_client_hints()`, `firefox_client_hints()`, `safari_client_hints()`.
  - `build_super_properties()` branches by profile kind and emits Phoenix's verified field order separately from Electron/web.
  - `encode_super_properties()` uses compact JSON + base64.
- `catalog.py`:
  - 60 profiles: 30 web, 24 desktop, 6 mobile apps.
  - Browser UA builders, platform tokens, browser detection, client hints, TLS targets.
  - Desktop channels: stable/ptb/canary/development × windows/macos/linux for Electron and Phoenix.
  - Mobile: Android googleRelease/betaRelease/canaryRelease and Samsung device profile; iOS/ipad; Android `android_version_code()` formula.
  - Aliases for `standard`, `phoenix`, `ptb`, `canary`, `development`, `samsung`, `android`, `iphone`, etc.
- `identity.py`:
  - `Identity` session state (`launch_id`, `launch_signature`, `heartbeat_session_id`, `device_vendor_id`, `installation_id`, `fingerprint`, cookies, locale, timezone, app_state, analytics_token, user_id, session_id).
  - 30-minute heartbeat rotation (`rotate_heartbeat_if_needed`).
  - `rest_headers()` includes fingerprint by default, cookies on browser/desktop REST only, installation ID when known.
  - `gateway_connect_headers()` mirrors browser headers without cookies.
  - `gateway_identify()` merges profile `gateway_client_state`, `extra_gateway_properties`, installation ID, capabilities, presence, compress, qos token.
  - `qos_heartbeat_payload()` default version 32; `time_spent_payload()` OP41.
  - `apply_experiments()`, `apply_apex_experiments()`, `apply_ready()`.
- `providers.py`:
  - retry-aware `request_json()` for 429/5xx/warm-up `retry_after`.
  - `decode_body()` / `read_urllib_body()` for gzip/deflate/zstd/brotli; urllib advertises only decodable encodings.
  - `fetch_cordapi_properties()`, `fetch_sockets_build()`, `fetch_sockets_scraped()`, `fetch_sockets_browsers()`.
  - balanced-brace `parse_global_env()`.
  - `fetch_discord_environment()` with `/app` first and sockets scraped fallback.
  - `fetch_apex_experiments()` persists installation.
- `fetch.py`:
  - `fetch_info_properties()` wrapper.
  - `fetch_update_version()` for app/Phoenix manifests.
  - Chrome/Firefox/Edge version fetchers.
  - `refresh_profile()` combines cordapi + manifest + sockets; channel-specific PTB/Canary native/Electron/build fields come from sockets; Safari version from sockets; Phoenix uses verified UA template.
  - `fetch_identity_seed()` logs in for cookies, calls `/experiments` with `X-Context-Properties`, applies fingerprint/installation/cookies, optionally calls apex.
- `render.py`:
  - `RenderMetrics` dataclass and sample fallback from real capture.
  - `fetch_render_metrics()` parses `/app` assets, samples CSS/JS (default up to 120), measures compressed/uncompressed sizes with thread pool.
  - `bootstrap_identity()` orchestrates refresh → env → seed → apex → render metrics (skipped for Phoenix).
- `science.py`:
  - `ClientUUID` 24-byte generator.
  - `ScienceSession` base properties, startup events, app_ui_viewed, ready_payload_received, dm_list_viewed, connection_resumed, reset, payload, submit.
  - Phoenix skips `libdiscore_loaded`; compression algorithm picks zstd-stream vs zlib-stream from identity gateway URL.
- `detect.py`: local macOS plist / Linux command version detection for browsers and Discord desktop channels.
- `transport.py`: `create_tls_session()` / `create_http_session()` with `curl_cffi`, `impit`, `primp`, `rnet`, `wreq`, and `tls_client`; profile-to-backend target mapping, auto selection, cookie capture, and `create_curl_session()` compatibility.
- `handoff.py`: REST-only `/auth/handoff` create and `/auth/handoff/exchange`, `HandoffError`, Set-Cookie merging into `Identity.cookies`, token redaction in repr, 429/5xx `retry_after` retries, selected TLS backend, and urllib fallback.
- `cli.py`: list/show/headers/seed/detect/session/bootstrap/science/handoff; token and analytics-token redaction by default; handoff requires `--confirm-live`.

### E. Bugs found during implementation and fixes

- `timezone` variable shadowed `datetime.timezone` in `Identity.__init__` → renamed import to `dt_timezone`.
- Mobile web profiles initially used numeric launch signature because `Profile.mobile` was true; fixed to numeric only for `kind == "mobile_app"`.
- `samsung_internet` profile id had an underscore; normalized to `samsung-internet-android`.
- `parse_global_env()` regex expected a trailing semicolon; real `/app` HTML ends with `}</script>` → replaced with balanced-brace parser.
- urllib did not decode gzip/zstd Discord responses → `UnicodeDecodeError` on `/app` and `/apex/experiments`; fixed with `decode_body()`/`read_urllib_body()` and `URLLIB_ACCEPT_ENCODING`.
- `/experiments` and `/apex/experiments` sometimes omit `installation` → added `apply_ready()` and `apply_apex_experiments()`.
- Phoenix profile initially guessed `Discord/<version>` UA and no Electron fields; binary analysis corrected it to `discord/<host> Chrome/152.0.7977.169 Electron/44.12.1`, verified XSP fields, capabilities 30717, client_state, no Sec-CH-UA, and no `libdiscore_loaded` science event.
- Electron desktop `tls_impersonate` changed from `chrome154` to `chrome152` to match Chromium 152.
- Desktop `os_version_is_release` was only Windows; web JS sends it on desktop generally → set true for Electron/Phoenix.
- Authenticated REST initially omitted `X-Fingerprint`; real web JS sends it when stored → default changed to include it.
- `/experiments` lacked `X-Context-Properties` → added `base64({"location":"Login"})`.
- QoS heartbeat default was 27 from older `discord.py-self`; current web JS uses 32 → default updated to 32.
- Render asset sampling initially selected only JS because CSS links appear later in `/app`; selection now reserves a CSS subset.
- Test count evolved from 13 initial tests to 23/24/25, then 26, 39, 54, 68, and finally 70 tests as provider, render, science, Phoenix, QoS, READY, CLI, handoff, profile-override, TLS backend mapping/selection/session, safe token checker, and handoff minimal-header cases were added.

### F. Verification history

- Unit/mock tests: 70 passing (identity catalog, headers/cookies/fingerprint, Gateway IDENTIFY, heartbeat rotation, experiments, refresh fallbacks, cordapi warm-up retry, sockets merge, Safari sockets fallback, GLOBAL_ENV parse, READY metadata, Phoenix verified identity, QoS ver32, render metrics sample, science startup sequence, bootstrap mock, CLI redaction, handoff create/exchange/flow, errors, cookies, CLI redaction, handoff minimal-header create and CLI flag, profile override hints/TLS recomputation, TLS backend mapping/selection/session normalization, minimal checker headers/redaction/CLI, and non-empty XSP `browser` for all profiles).
- Public live E2E (no token): cordapi GET/POST, sockets `/discord/build` `/discord/scraped` `/browsers`, `/app` GLOBAL_ENV, login cookies, `/experiments`, `/apex/experiments`, render metrics (120 assets; compressed 5,015,045 / uncompressed 18,472,419 bytes), Web/Phoenix/Electron Development profile generation, Gateway HELLO op10 (heartbeat 41250) without IDENTIFY.
- Handoff unauthenticated probes (no token): exchange `TOKEN_INVALID` / `BASE_TYPE_REQUIRED` / `CONTENT_TYPE_INVALID`, create `401`/`0`, response cookies, and exchange ignoring `Authorization` were verified.
- Handoff authenticated E2E (2026-12-21, verification Chrome 142 token; not stored/logged): same-profile Chrome 142 handoff, Chrome 142 → Desktop handoff, Desktop Gateway READY (op10 heartbeat 41250), Desktop/source REST 200 at +20s/+40s, and a new Discord Client session in `/auth/sessions` were verified. A chained run also verified `Chrome 142 → Desktop → Firefox → Edge → iPhone → Android` with all six tokens REST 200 at +20s and Firefox/Edge/Discord iOS/Discord Android sessions.
- General authenticated E2E was not run: no real-token login/IDENTIFY outside the handoff test was performed, and no credential search was performed.


