# AGENTS.md

Operational guide for coding agents working on `discord-identity`.

## Purpose

This project generates **one coherent Discord client identity** from a profile that matches the token's source client. Discord binds tokens to the client identity that created them (see `dolfies/discord.py-self#954`). A mismatch in UA, `Sec-CH-UA`, `X-Super-Properties`, cookies, Gateway IDENTIFY, or TLS can invalidate the token and log out the source session.

The library is standalone Python (3.10+) and uses the standard library by default. TLS impersonation is optional. `.[tls]` installs `curl_cffi>=0.17` and `impit>=0.15.4`; `create_tls_session(identity, backend="auto")` prefers `impit` where it supports the profile and falls back to `curl_cffi`. Optional backends: `primp`, `rnet`, `wreq`, `tls_client` (or `.[tls-all]`).

## Commands

Run from the repository root:

```bash
python3 -m compileall -q .
python3 -m unittest discover -s tests -v
python3 -m discord_identity list
python3 -m discord_identity show chrome-windows
python3 -m discord_identity headers chrome-windows --token "$TOKEN"
python3 -m discord_identity bootstrap chrome-windows
python3 -m discord_identity science chrome-windows --analytics-token "$ANALYTICS" --user-id "$USER_ID"
python3 -m discord_identity detect
python3 -m discord_identity handoff create chrome-windows --token "$TOKEN" --confirm-live
python3 -m discord_identity handoff exchange discord-desktop-stable-windows --key "$KEY" --handoff-token "$HANDOFF_TOKEN" --confirm-live
python3 -m discord_identity handoff flow chrome-windows discord-desktop-stable-windows --token "$TOKEN" --confirm-live
cd worker && npm test
cd worker && npm run export
```

Test baseline: **Python 54 tests**, **Worker 89 tests**, all passing.

## Non-negotiable invariants

1. **One identity object per token/session.** REST headers, `X-Super-Properties`, Gateway upgrade headers, IDENTIFY properties, OP40/OP41, and `/science` must derive from the same `Identity`.
2. **Never probe a token with a different identity.** Do not run live `/users/@me` checks with curl/urllib/another profile. A wrong-UA probe can invalidate a fresh token.
3. **Do not use live Discord tokens in tests.** No token in unit tests, fixtures, logs, CLI output, or commits. `headers` and `science` redact tokens by default.
4. **Do not search for credentials.** Only use a token if the user explicitly supplies one for a constrained test.
5. **Source profile must match the token origin.** Chrome/Brave/Edge/Firefox/Safari/Opera/Vivaldi/Chromium/Samsung Internet, Electron desktop channels, Phoenix, Android/iOS apps are distinct profiles.
6. **Browser/desktop vs native mobile headers differ.**
   - Browser/desktop: cookies on REST only, never on Gateway; Origin/Referer/Sec-Fetch; client hints where applicable.
   - Native mobile apps: no browser cookies/client hints/Origin/Sec-Fetch; UA `Discord-Android/<versionCode>;RNA` or iOS CFNetwork format; `client_build_number` must match UA.
7. **Phoenix has no `Sec-CH-UA`** in its verified header set; Electron/web Chromium profiles do.
8. **`X-Fingerprint` is sent on authenticated REST if stored** (matches real web client JS). Gateway never sends cookies.
9. **`launch_signature`:**
   - web/desktop: UUIDv4 with the 12 client-mod bits cleared (`CLIENT_MOD_BITS`).
   - mobile app: numeric nanosecond-style string.
10. **Heartbeat rotation:** `client_heartbeat_session_id` rotates every 30 minutes (`HEARTBEAT_SESSION_TTL`). Keep launch ID and signature stable for the process.
11. **Compact JSON everywhere:** XSP and Gateway frames use `separators=(",", ":")`.
12. **QoS heartbeat version:** current web JS uses `ver: 32`; profile field `qos_heartbeat_version` defaults to 32.
13. **No AI attribution in commits/PRs.** Never add `Generated with Devin` or `Co-Authored-By: Devin`.

## Directory map

```text
discord_identity/
├── models.py        Profile dataclass, locale helpers, Profile.with_overrides()
├── properties.py    XSP builders, GREASE/Sec-CH-UA, launch signatures, compact JSON
├── catalog.py       60 profiles, fallback versions, aliases, Android versionCode
├── identity.py      Identity: REST/Gateway headers, IDENTIFY, OP40/OP41, session state
├── providers.py     cordapi/sockets/GLOBAL_ENV/apex, retry-aware HTTP, body decoding
├── fetch.py         profile refresh, update manifests, browser versions, experiments seed
├── render.py        /app asset measurement, RenderMetrics, bootstrap_identity()
├── science.py       ClientUUID, ScienceSession startup/render events, submit
├── detect.py        local browser/desktop version detection
├── transport.py     TLS impersonation backends and profile target mapping
├── handoff.py       REST-only /auth/handoff create/exchange, error handling, cookie capture
├── cli.py           list/show/headers/seed/detect/session/bootstrap/science/handoff
└── __init__.py      public exports
tests/
├── test_identity.py
├── test_research.py
├── test_transport.py
└── test_handoff.py
worker/
├── src/index.js     public token-free API routes / validation / CORS
├── src/identity.js  JS Identity: REST/Gateway headers, IDENTIFY, OP40/OP41
├── src/properties.js XSP, client hints, launch signatures, locale helpers
├── src/useragent.js UA parsing, profile derivation, custom UA overrides
├── src/profiles.js  generated from Python catalog (do not edit)
├── scripts/export_data.py  Python -> profiles.js + test/fixtures.json
├── test/            Node API/UA/XSP tests + Python parity fixtures (89 tests)
├── wrangler.jsonc   Workers config
├── README.md        API documentation (English)
└── README.ja.md     API documentation (Japanese)
```

## Profile model

`Profile` is a frozen dataclass. Use `profile.with_overrides(...)` or `get_profile(id, **overrides)`. Do not mutate shared catalog profiles.

When overriding `browser_version` / `browser_major` / `user_agent` on an existing profile, `get_profile()` recomputes matching client hints and `tls_impersonate` automatically. Explicit `client_hints` / `tls_impersonate` overrides are preserved, so keep them consistent with the selected version.

Important fields:

- `kind`: `web | desktop | mobile_app`
- `family`: `chrome`, `brave`, `edge`, `firefox`, `safari`, `opera`, `vivaldi`, `chromium`, `samsung_internet`, `discord_desktop`, `discord_phoenix`, `discord_android`, `discord_ios`
- `platform`: `windows | macos | linux | android | ios`
- `browser`, `browser_type`, `browser_major`, `browser_version`
- `client_version`, `client_build_number`, `native_build_number`
- `os_name`, `os_version`, `os_version_is_release`, `os_sdk_version`, `os_build_revision`, `os_arch`, `app_arch`
- `device`, `device_model_name`, `design_id`, `device_vendor_id`, `install_source`
- `user_agent`, `release_channel`, `default_app_state`
- `extra_properties`, `extra_gateway_properties`, `gateway_client_state`
- `capabilities`, `qos_token`, `qos_heartbeat_version`, `transport_compression`, `presence_afk`
- `mobile`, `browser_like`, `uses_cookies`, `uses_client_hints`, `uses_fingerprint`, `uses_timezone`, `uses_debug_options`
- `include_libdiscore_loaded` (false for Phoenix)
- `tls_impersonate`, `accept_encoding`, `client_hints`, `locale`, `timezone`
- `experimental`, `notes`, `source_urls`

### Adding/changing a profile

1. Prefer live-verified values from official packages/APIs; do not guess.
2. For web profiles, `browser` in XSP must mirror Discord `web.js` `eh()` detection:
   - Brave → `Chrome` (desktop) / `Android Chrome`
   - Samsung Internet → `Android Chrome`
   - Edge → `Edge` / `Android Edge`
   - Safari iOS → `Mobile Safari`
   - Firefox Android → `Android Firefox`
3. Chromium client hints use Chromium's deterministic GREASE order (`chromium_brand_versions`).
4. Firefox sends no Chromium hints; `Alt-Used: discord.com`, `TE: trailers`.
5. Safari sends no Chromium hints; `Priority: u=3, i`.
6. Mobile Android `client_build_number` must equal versionCode in `Discord-Android/<code>;RNA`; use `android_version_code()`.
7. Mobile iOS uses `Discord/<build> CFNetwork/<ver> Darwin/<ver>` and `client_version` without ` - rn`.
8. Add/update tests for any new profile fields, UA, client hints, and science behavior.

## Providers and HTTP rules

`providers.py` is the only place that should implement cross-provider HTTP behavior.

### Sources and precedence

- **cordapi.dolfi.es** (`POST /api/v2/properties/{web|windows|mac|linux}`)
  - full object: `properties`, `encoded`, `extra_gateway_properties`, `metadata`
  - may return warm-up body with `retry_after`
  - `browser=brave` is invalid; `browser=edge` can warm up; Safari UA can be mojibake
- **api.sockets.lol**
  - `/discord/build`: `Discord`, `DiscordPTB`, `DiscordCanary`; Windows fields `os_build_revision`, `os_version_is_release`, channel-specific native/Electron/build
  - `/discord/scraped`: `GLOBAL_ENV`
  - `/browsers`: current browser versions
- **Discord update manifests**
  - `app`: `https://updates.discord.com/distributions/app/manifests/latest`
  - `phoenix`: `https://updates.discord.com/distributions/phoenix/manifests/latest`
- **Discord web**
  - `/app` `window.GLOBAL_ENV`
  - `/login` cookies
  - `/experiments?with_guild_experiments=true`
  - `/apex/experiments?surface=2`

### Retry/encoding requirements

- `request_json()` must honor `retry_after` / `Retry-After` and retry 429/5xx and cordapi warm-up bodies.
- urllib does not auto-decompress. Use `decode_body()` / `read_urllib_body()` for gzip/deflate/zstd.
- When using urllib with identity headers, replace `Accept-Encoding` with `URLLIB_ACCEPT_ENCODING` so the server returns an encoding we can decode.
- `/app` `GLOBAL_ENV` must be parsed with the balanced-brace parser in `parse_global_env()`; real HTML ends with `}</script>` and has nested objects plus `Date.now()`.
- Do not assume `/experiments` or `/apex/experiments` always returns `installation`; persist it from READY via `identity.apply_ready()`.

## Identity/header rules

`Identity` methods:

- `super_properties()` — rotates heartbeat if needed; builds exact profile property order
- `encoded_super_properties()`
- `gateway_properties()`
- `rest_headers(token, include_cookies=True, include_fingerprint=True, json_body=False)`
- `unauthenticated_headers()`
- `gateway_url(transport_compression=None)`
- `gateway_connect_headers()`
- `gateway_identify(token, ...)`
- `gateway_identify_json(token, ...)`
- `qos_heartbeat_payload(sequence=0, ...)` — default profile version 32
- `time_spent_payload()`
- `apply_experiments()`, `apply_apex_experiments()`, `apply_ready()`

Header behavior:

- `rest_headers()` includes `X-Fingerprint` by default when known. Pass `include_fingerprint=False` only for a deliberate reason.
- Cookies are included on browser/desktop REST only; never on Gateway.
- `X-Installation-ID` included when known.
- `X-Debug-Options: bugReporterEnabled` for web/desktop; omitted for native mobile.
- Native mobile profiles omit Origin/Referer/Sec-Fetch/cookies/timezone/debug.
- Gateway upgrade headers include UA, Origin (browser-like), Accept-Language, Accept-Encoding, Cache-Control/Pragma, Sec-WebSocket-Extensions; no cookies.

## TLS impersonation backend rules

`transport.py` owns all optional TLS/HTTP2 impersonation engines:

- `TLS_BACKENDS = ("curl_cffi", "impit", "primp", "rnet", "wreq", "tls_client")`.
- `create_tls_session(identity, backend="auto", proxy=..., timeout=..., **kwargs)` returns a requests-like session. `create_http_session` is an alias; `create_curl_session` remains for compatibility and forces `curl_cffi`.
- `auto` priority: `impit` → `curl_cffi` → `wreq` → `primp` → `rnet` → `tls_client`, choosing the first installed backend with a strict profile mapping.
- `impit` is strict for supported Chrome/Firefox desktop/web and iOS web profiles; Safari macOS, Android Chrome, and Discord iOS app profiles fall back to `curl_cffi` under `auto`. Explicit backends use best-effort nearest-version mappings.
- `tls_target_for_backend(profile, backend, strict=False)` maps from `profile.tls_impersonate` (nearest available backend version). `resolve_tls_backend(identity, backend)` validates availability and selection.
- Handoff, `fetch_identity_seed`, `request_json(..., identity=...)`, `fetch_apex_experiments`, `fetch_discord_environment`, `ScienceSession.submit`, and `bootstrap_identity` accept/pass a backend. CLI commands accept `--tls-backend`.
- Adapters normalize response status/headers/content and cookies into `TLSResponse` / `CookieStore`; preserve repeated `Set-Cookie` values.
- Never claim zero detection. TLS/JA3/JA4 is one signal; keep headers, XSP, cookies, Gateway IDENTIFY, IP, and behavior coherent.

## Handoff rules

`handoff.py` implements the REST-only `/auth/handoff` → `/auth/handoff/exchange` flow.

- `POST /api/v9/auth/handoff` requires `Authorization` (the source token) and JSON body `{"key": "<UUID>"}`; response is `{"handoff_token": "..."}`.
- `POST /api/v9/auth/handoff/exchange` is unauthenticated. Do not send `Authorization`. It requires `Content-Type: application/json` and JSON body `{"key": "...", "handoff_token": "..."}`; response is `{"token": "...", "user": {...}}`.
- Handoff tokens are single-use and valid only from the same IP that created them (Userdoccers).
- Exchange response `Set-Cookie` (`__dcfduid`, `__sdcfduid`) is merged into the target `Identity.cookies`; cookies are also set on error responses.
- Verified unauthenticated contract: missing/invalid fields → `400` code `50035` (`BASE_TYPE_REQUIRED`, `TOKEN_INVALID`); missing/wrong `Content-Type` → `400` code `50035` (`CONTENT_TYPE_INVALID`); create without/with invalid `Authorization` → `401` code `0`. Exchange ignores an `Authorization` header.
- `handoff_identity()` uses separate source and target `Identity` objects and separate sessions. Never share a session/TLS context across differing identities.
- CLI `handoff create|exchange|flow` requires `--confirm-live`; tokens and handoff tokens are redacted unless `--show-token`.
- Live-verified (2026-12-21, one verification token minted with Chrome 142 Windows UA; token not stored/logged):
  - Source identity was Chrome 142 Windows with the exact UA, `Sec-CH-UA` 142 (`chromium_client_hints`), and `tls_impersonate="chrome142"`.
  - `Chrome 142 → Chrome 142` REST-only handoff worked; exchanged token REST 200; source token REST 200.
  - `Chrome 142 → Desktop` (`discord-desktop-stable-windows`) REST-only handoff worked; the exchanged Desktop token reached Gateway READY (HELLO op10 heartbeat 41250, READY with user/analytics/session fields) and REST 200 at +20s/+40s; the source token stayed REST 200 at +20s/+40s. `/auth/sessions` showed a new `Discord Client` session alongside Chrome sessions.
  - Chained REST-only handoff on the same token: `Chrome 142 → Desktop → Firefox → Edge → iPhone → Android`. Every create/exchange succeeded, each new token returned `/users/@me` 200, all six tokens were still REST 200 at +20s, and `/auth/sessions` showed Firefox, Edge, Discord iOS, and Discord Android client sessions.
- Still open: long-term stability beyond 40s (chained tokens were checked to +20s), other browser/version/channel combinations, exact exchange header/cookie/fingerprint/TLS requirements (the test used fully coherent Chrome 142, Desktop, Firefox, Edge, iOS, and Android profiles), Gateway READY for every chained hop (only the Desktop hop was Gateway-verified), reuse/wrong-key/IP-mismatch/expiry errors, and behavior when source and target are on different IPs. Treat the results as verified for these profile pairs, not as a universal guarantee.

## Cloudflare Worker rules

`worker/` is a public, token-free identity/properties API intended to be used like `api.sockets.lol` / `cordapi.dolfi.es`.

- The Worker must never accept or return Discord tokens or cookies. Reject `token`, `authorization`, `cookie(s)`, `access_token`, `handoff_token`, `refresh_token`, `session_token` in query/body; return no `Authorization`/`Cookie` headers and omit `token` from IDENTIFY.
- `GET /` serves the landing/docs page (`src/landing.js`); the API lives under `/api` (`/api`, `/api/v1/*`, `/api/v2/properties/*`). Legacy `/v1/*` paths redirect to `/api/v1/*` with `308`; `/docs` redirects to `/`.
- Do not add `/auth/handoff` endpoints to the public Worker. Handoff requires a Discord token and stays in the local CLI/Python API.
- The Worker is stateless. Callers pass `launch_id`, `launch_signature`, `heartbeat_session_id`, `device_vendor_id`, and `initialization_timestamp` back on subsequent requests; heartbeat rotation is the caller's responsibility.
- `src/profiles.js` and `test/fixtures.json` are generated from the Python catalog/fixtures. After changing profiles/properties/identity behavior, run `cd worker && npm run export` and keep all 60-profile parity tests passing.
- `src/useragent.js` parses all catalog UAs and derives profiles when `profile` is omitted. `user_agent` + `xsp`/`super_properties`/`xsp_b64` overrides must stay reflected in `properties`, `encoded`, headers, and IDENTIFY. Keep the 60-profile UA round-trip tests passing.
- OS/platform coverage: `/api/v1/platforms` and `/api/v1/platforms/:platform` expose per-OS counts, kinds, families, profile IDs, and examples; `/api/v1/profiles` returns `facets` (`platforms`, `kinds`, `families`), normalizes platform aliases (`win`/`mac`/`osx`/`darwin`/`iphone`/`ipad` etc.), and rejects unknown `kind`/`platform`/`family` filters with `400 invalid_filter` and `details.available`. The root `/api` document lists `endpoints.platforms`, `platforms`, and OS-specific example URLs. The landing page (`src/landing.js`) has a `Platforms & OS` section with OS tabs, a dynamic per-OS profile browser backed by `/api/v1/profiles`, and per-OS examples. Do not invent unverified OS profiles (for example ChromeOS).
- Run `cd worker && npm test`; keep all parity/UA/API tests passing. The Worker has no API-key auth by design.
- Keep Worker docs bilingual: `worker/README.md` is English and `worker/README.ja.md` is Japanese. Root docs use `README.md` / `README.ja.md`; report uses `REPORT.md` / `REPORT.ja.md`.

## Phoenix verified facts

From downloaded official Phoenix Development 2.0.101991 Windows x64 (`DiscordDevelopment.exe`):

- UA template:
  `Mozilla/5.0 (<platform token>) AppleWebKit/537.36 (KHTML, like Gecko) discord/<client_version> Chrome/152.0.7977.169 Electron/44.12.1 Safari/537.36`
- Binary embeds fallback host versions `1.0.9274` / `0.0.421` / `1.0.175`, and mobile `360.0` / `360.7`
- `WebSuperProperties` field list/order:
  `os, browser, device, device_model_name, system_locale, has_client_mods, client_version, release_channel, device_vendor_id, design_id, browser_user_agent, browser_version, os_version, os_version_is_release, os_sdk_version, client_build_number, client_event_source, client_launch_id, install_source, launch_signature, client_heartbeat_session_id, client_app_state, os_arch, app_arch, window_manager, distro, runtime_environment, display_server, os_build_revision, native_build_number`
- Header names include `Referer`, `Sec-Fetch-*`, `User-Agent`, `X-Super-Properties`, `Accept-Language`, `X-Discord-Locale`, `X-Debug-Options`, `X-Routing-Key`; no `Sec-CH-UA`
- IDENTIFY client_state extra: `highest_last_message_id: "0"`, `read_state_version: 0`, `user_guild_settings_version: -1`, `user_settings_version: -1`, `private_channels_version: "0"`, `api_code_version: 0`
- `capabilities: 30717`
- Science events: `session_start_client`, `app_ui_viewed`, `ready_payload_received`, `dm_list_viewed`; no `libdiscore_loaded`
- Runtime host version comes from the install/manifest (2.0.101991 for Development); exact installation-specific values may require overrides.
- `tls_impersonate` uses `chrome152` (closest to Chromium 152).

## Electron Development verified facts

From official Electron Development 1.0.1065 Windows x64:

- `app.asar` / `discord_desktop_core/core.asar` are bootstrappers; the web app loads from `discord.com/app`
- `build_info.json` version `1.0.1065`
- Web client JS behavior:
  - authenticated REST sends `X-Fingerprint` when stored
  - `/experiments` sends `X-Context-Properties: base64({"location":"Login"})`
  - QoS heartbeat `ver: 32`
  - startup science order includes `libdiscore_loaded`
  - `X-Routing-Key`, `X-Discord-TC`, `X-Failed-Requests` are client-side optional headers
- Electron desktop profile `tls_impersonate` is `chrome152`; `os_version_is_release` true.

## Render and science rules

`render.py`:

- `fetch_render_metrics()` fetches `/app`, parses assets, measures CSS/JS compressed/uncompressed sizes (representative sample, default max 120).
- `bootstrap_identity()` order: refresh profile -> `/app` env -> login cookies + `/experiments` -> `/apex/experiments` -> render metrics (skipped for Phoenix).
- Do not fetch web render metrics for Phoenix; Phoenix is a native renderer.

`science.py`:

- `ClientUUID` matches Discord's 24-byte layout: user/fingerprint seed low32, high32, randomPrefix, creationTime low/high, sequence.
- `ScienceSession` emits base decorator fields on every event.
- `startup_events()` skips `libdiscore_loaded` when `profile.include_libdiscore_loaded` is false.
- `payload()` adds `client_send_timestamp` to each event; no automatic fingerprint at event top level.
- `submit()` posts to `/api/v9/science` with `identity.rest_headers(auth_token, json_body=True)`.
- Never send science without an analytics token from READY (or `/users/@me?with_analytics_token=true`) in production.

## Error signatures and known fixes

| Error / signal | Meaning | Project handling |
|---|---|---|
| `1001` WS close | Cloudflare terminated upgrade (TLS/HTTP2/header mismatch) | Match identity + TLS target; Gateway headers mirror REST |
| `4003` WS close | Session invalidated | Do not reconnect with same identity; source identity mismatch likely |
| `4004` WS close | Auth failed/token rejected | Terminal; no reconnect |
| REST `401` | Token dead; source session may be logged out | Stop; do not probe with another profile |
| `429` with `retry_after` | Rate limited | Wait then retry same request (`request_json`) |
| cordapi `Resource not yet loaded` | Warm-up | Sleep `retry_after` then retry |
| `UnicodeDecodeError` on body | Compressed HTTP body not decoded | Use `decode_body` / `read_urllib_body`; advertise decodable encodings |
| Safari cordapi UA mojibake | Upstream provider bug | Do not trust cordapi Safari UA; use own UA/sockets |
| `/experiments` missing `installation` | Server behavior change | Use `/apex/experiments` and `apply_ready()` |
| `browser=brave` Validation Error | cordapi unsupported | Build Brave profile locally; use Chrome version + Brave brand |
| `browser=edge` warm-up | cordapi lazy load | Retry via `request_json` or build Edge from edgeupdates/sockets |
| handoff `400` code `50035` `TOKEN_INVALID` | handoff token invalid/reused/expired/wrong key | Check single-use, key, and same-IP requirement; do not retry with a different identity |
| handoff `400` code `50035` `CONTENT_TYPE_INVALID` | exchange missing `application/json` | Use `identity.rest_headers(None, json_body=True)` |
| handoff `401` code `0` | create missing/invalid source `Authorization` | Use the source token and source identity; stop on failure |

## Testing protocol

1. Run `python3 -m compileall -q .` and `python3 -m unittest discover -s tests -v`.
2. New feature/bug fix must add or update a unit test in `tests/test_identity.py`, `tests/test_research.py`, or `tests/test_handoff.py`.
3. Mock network calls in unit tests; never hit Discord authenticated endpoints.
4. Public read-only E2E checks allowed only when explicitly requested; use no token unless user provides one and approves scope.
5. For CLI tests, assert tokens/analytics tokens are redacted by default.
6. After test runs, remove `__pycache__` only if cleaning; do not commit caches.

## Research references

Core issue:
- https://github.com/dolfies/discord.py-self/issues/954
- https://github.com/dolfies/discord.py-self/issues/952
- https://github.com/dolfies/discord.py-self/discussions/938
- https://github.com/dolfies/discord.py-self/issues/951
- https://github.com/dolfies/discord.py-self/issues/766
- https://github.com/dolfies/discord.py-self/issues/500

Related implementations/docs:
- https://github.com/dolfies/discord.py-self (tracking.py, http.py, gateway.py)
- https://github.com/Copycord/Copycord/commit/ba5a41bcbdcb4304b5dab48d23b14ae27ee33586
- https://github.com/VRonGitHub/RustCord/pull/320
- https://github.com/VRonGitHub/RustCord/pull/194
- https://github.com/VRonGitHub/RustCord/issues/153
- RustCord reports referenced by PR #320: issues #37, #75, #84, #86, #90, #153, #283, #284, #301, #307
- https://github.com/Copycord/Copycord/pull/249
- https://github.com/dolfies/discord.py-self/pull/939
- https://github.com/discord-userdoccers/discord-userdoccers/issues/627
- https://github.com/discord-userdoccers/discord-userdoccers/pull/629
- https://github.com/discord/discord-api-docs/issues/8339
- https://github.com/discord/discord-api-docs/issues/5890
- https://docs.discord.foundation/reference
- https://docs.discord.foundation/authentication
- https://docs.discord.foundation/topics/experiments
- https://docs.discord.foundation/topics/captcha-handling
- https://log.listeningkit.com/docs/howItWorks/platforms/discord/systems

Providers / Phoenix / packages:
- https://cordapi.dolfi.es/ (GET root/static/API; no public source found)
- https://api.sockets.lol/discord/build
- https://api.sockets.lol/discord/scraped
- https://api.sockets.lol/browsers
- https://github.com/Probabilities/Discord-Api
- https://updates.discord.com/distributions/app/manifests/latest
- https://updates.discord.com/distributions/phoenix/manifests/latest
- https://github.com/Vendicated/DiscordPhoenixPatcher
- https://github.com/sunbird-tools/sunbird
- https://github.com/RoxasYTB/project-phoenix/blob/main/docs/ANTI_ABUSE_PARITY.md
- https://github.com/Clypus/phoenix-selfbot
- https://github.com/Masterain98/discord-quest-helper
- https://github.com/sparklost/endcord

## Historical investigation and decision log

Read this before changing identity logic. Most rules above exist because of a concrete failure observed during the investigation.

### Origin

- The work began while debugging token invalidation in an earlier client implementation. Chrome-origin tokens used with Desktop headers caused Gateway `4004` and REST `401`, often invalidating the source session.
- REST-only `/auth/handoff` → `/auth/handoff/exchange` was tested with Desktop and Chrome source identities. Chrome-origin handoff tokens still expired; a Desktop token with a consistent `discord.py-self` Desktop context worked.
- The root cause was identified in `discord.py-self#954`: tokens are bound to the source client identity. This standalone identity library was created as the fix.

### Issue #954 and related reports

- #954 (2026-12-19): `1001 → 4003 → 4004 → 401` when client identity does not match the token source.
  - Brave 159 token + Chrome 160 identity → dead; Brave session logs out.
  - Desktop 1.0.9275 (Electron 44.13.2, Chromium 152.0.7977.169, native 101989) + Chrome web → dead.
  - Chrome 160 token + Chrome 160 REST/Gateway → works.
  - Firefox token presented as Chrome → dead.
  - urllib/curl/old-UA probing can kill a fresh token before connect.
- Required fields: matching UA/Sec-CH-UA, XSP + Gateway IDENTIFY (`launch_signature`, rotating `client_heartbeat_session_id`, `client_app_state`, current build), desktop `client_version`/`native_build_number`/`os_build_revision`, REST-only login cookies, Gateway headers matching REST, IDENTIFY `capabilities: 1767421`, `client_state`, `qos_token`, transport-matching `compress`, OP40/OP41, and not logging out the source session.
- Comments: assert34 suggested identity profiles / one-time login / JS capture; aamiaa's API-only tests showed XSP `browser` and XSP `os` + IP changes can invalidate, while UA/Sec-CH-UA/cookies/launch signature/session/build/browser version alone did not in that API test. This library still matches everything.
- Related: #952 (1001/4003/4004), #938 (4004 after hCaptcha), #951 (TLS fingerprints), #766 (cordapi outage), #500 (TLS fingerprinting).
- Copycord `ba5a41b`: web IDENTIFY capabilities `1767421`, compact JSON, READY timing, curl_cffi 0.17.1.
- RustCord PR #320/#194 and related issues: fresh logins dying after first API request, TLS/HTTP2 fingerprinting, source-identity mismatch.

### Provider findings

- cordapi:
  - GET `/` is static HTML/CSS/logo only; no server source/JS.
  - GET `/api/v2` → `{"latest":true,"deprecated":false}`.
  - GET `/api/v2/properties/web` → summary; POST full properties.
  - Warm-up body has `retry_after`; 429/5xx must retry.
  - `browser=brave` invalid; `browser=edge` can warm up; Safari UA can be mojibake.
- sockets.lol:
  - `/discord/build` has `Discord`/`DiscordPTB`/`DiscordCanary`, including Windows `os_build_revision`, `os_version_is_release`, channel-specific native/Electron/build.
  - `/discord/scraped` has GLOBAL_ENV; `/browsers` has browser versions.
  - Public repo `Probabilities/Discord-Api` has README/API docs only.
- Discord web:
  - `/app` GLOBAL_ENV ends `}</script>` (no semicolon) and contains nested objects + `Date.now()`.
  - `/experiments` and `/apex/experiments` may omit `installation`; READY may carry it.
  - Web JS sends `X-Fingerprint` on authenticated REST when stored, `X-Context-Properties` for context, QoS ver 32, and emits the five startup science events.
  - Client UUID is 24 bytes: seed low/high, random prefix, creation time low/high, sequence.

### Phoenix Development 2.0.101991 binary findings

- Native Rust/GPUI binary contains GPUI vendor and `libdiscord` identity/startup/client_versions paths.
- UA template verified: `Mozilla/5.0 (<platform>) AppleWebKit/537.36 (KHTML, like Gecko) discord/<host> Chrome/152.0.7977.169 Electron/44.12.1 Safari/537.36`.
- Embedded Electron fallbacks `1.0.9274` / `0.0.421` / `1.0.175`; mobile `360.0` / `360.7`; manifest host version `2.0.101991`.
- `WebSuperProperties` fields/order verified; `install_source`, `device_model_name`, `design_id`, `os_build_revision`, `native_build_number` included.
- Header names include `Referer`, `Sec-Fetch-*`, `User-Agent`, `X-Super-Properties`, `Accept-Language`, `X-Discord-Locale`, `X-Debug-Options`, `X-Routing-Key`; no `Sec-CH-UA`.
- IDENTIFY `client_state` has extra fields (`highest_last_message_id`, `read_state_version`, `user_guild_settings_version`, `user_settings_version`, `private_channels_version`, `api_code_version`); `capabilities: 30717`.
- Science events lack `libdiscore_loaded`; include `session_start_client`, `app_ui_viewed`, `ready_payload_received`, `dm_list_viewed`.

### Electron Development 1.0.1065 package findings

- `app.asar` and `discord_desktop_core/core.asar` are bootstrappers only; web UI loads from `discord.com/app` at runtime.
- `build_info.json`: development, version `1.0.1065`.
- `discord_desktop_core` module was downloaded separately and inspected; identity logic lives in the web app JS, not the bootstrapper.
- Desktop `tls_impersonate` uses `chrome152`; `os_version_is_release` true.

### Implementation decisions and bug fixes

- One `Identity` owns REST, XSP, Gateway upgrade headers, IDENTIFY, OP40/OP41, and science; no separate header builders that can drift.
- Standard library by default; optional TLS impersonation backends (`curl_cffi`, `impit`, `primp`, `rnet`, `wreq`, `tls_client`) are selected through `create_tls_session()` for handoff, seeding, apex, science submit, bootstrap, and CLI.
- Profile catalog is static fallback data; live refresh combines cordapi + manifest + sockets. Desktop PTB/Canary native/Electron/build come from sockets; stable uses cordapi/manifest.
- Fixed: `timezone` shadowing `datetime.timezone`; mobile web wrongly using numeric launch signature; `samsung_internet` id underscore; GLOBAL_ENV regex needing semicolon; urllib compressed-body `UnicodeDecodeError`; missing installation handling; Phoenix UA initially guessed wrong; Electron TLS target chrome154→chrome152; desktop `os_version_is_release` only Windows; authenticated REST omitting `X-Fingerprint`; missing experiments `X-Context-Properties`; QoS 27→32; render asset sampling excluding CSS.
- Test count evolved 13 → 23/24/25 → 26 → 37 → 39 → 54 as provider/render/science/Phoenix/QoS/READY/CLI/handoff, profile-override, and TLS backend mapping/selection/session tests were added.
- Public live E2E (no token): cordapi GET/POST, sockets endpoints, `/app` env, cookies/fingerprint, apex, render metrics (120 assets; compressed 5,015,045 / uncompressed 18,472,419 bytes), Web/Phoenix/Electron profiles, Gateway HELLO op10 (heartbeat 41250) without IDENTIFY.
- Handoff unauthenticated live probes (2026-12-21): `POST /api/v9/auth/handoff/exchange` returned `400`/`50035` with `TOKEN_INVALID`, `BASE_TYPE_REQUIRED`, and `CONTENT_TYPE_INVALID` as expected; `POST /api/v9/auth/handoff` returned `401`/`0` without a valid source `Authorization`; exchange responses set `__dcfduid`/`__sdcfduid` cookies; exchange ignored a bogus `Authorization` header.
- Handoff authenticated live E2E (2026-12-21): a verification Chrome 142 token was used for same-profile and Chrome 142 → Desktop REST handoff, Desktop Gateway READY, REST 200 at +20s/+40s, and source-session survival; no token was stored or logged. A chained run also verified `Chrome 142 → Desktop → Firefox → Edge → iPhone → Android` with all six tokens REST 200 at +20s and target-platform sessions in `/auth/sessions`.
- 9-token Chrome 142 matrix (2026-12-21): T1 was already 401; T2–T9 (8 distinct accounts) all completed same-profile and 5-hop chains with every hop REST 200; source tokens were REST 200 and Gateway READY 8/8. T2 target Gateway: Desktop/Firefox/iPhone READY, Edge/Android `op9` (INVALID_SESSION, unresolved). `/auth/handoff/exchange` returned `429` with `retry_after` 3595.758s during the run; wrong key returned 400/50035 and did not consume the handoff token (correct key still worked). Details in `REPORT.md` / `REPORT.ja.md`.
- Follow-up after rate limit reset (2026-12-21, same Chrome 142 tokens): T1–T9 all REST 200; fresh direct Edge/Android handoffs both reached Gateway READY (earlier `op9` not reproduced); Edge/Android targets and sources REST 200 at +20s/+60s; handoff token reuse returned `429` (`retry_after` 1.451s, then 3596.615s), not `400 TOKEN_INVALID`.
- Live arbitrary UA / XSP API verification on `https://mee.bar/api` (2026-12-21): 981 checks, 0 failures (60 explicit profile+UA, 27 derived, 10 custom UA cases, XSP overrides/session sync, token/cookie rejection).
- Latent bug fixes (2026-12-21): Python `get_profile()` now recomputes client hints / `tls_impersonate` for web/desktop/mobile UA & version overrides; Worker `xsp` session fields sync into `identity`/headers/OP41, non-string `xsp.browser_user_agent` rejected, body size measured in bytes, QoS version string converted, `gatewayUrl(null)` null-safe, invalid `heartbeat_ttl` falls back.
- TLS impersonation backends (2026-12-21): added `create_tls_session`/`create_http_session` with `impit` preferred under `auto` where supported, plus `primp`, `rnet`, `wreq`, and `tls_client` adapters; integrated into handoff, seeding, apex, science submit, `/app` bootstrap, and CLI `--tls-backend`; 54 Python tests pass; all six backends reached HTTP/2 and Chrome 142 matched the same JA4; `bootstrap_identity()` with `impit` succeeded.
- Chrome version drift verification (2026-12-21): public sources reviewed (discord.py-self#954 including aamiaa's API-only browser_version result, better.py-self#39, discord-join-requests#8); with the provided Chrome 142 tokens, Chrome 143/149 identities, a handoff-minted Chrome 148 token used with Chrome 149 identity, and partial XSP/UA version mismatches all returned REST 200 + Gateway READY; exact identities stayed 200 at +10s; T1–T9 all 200 afterward. Re-run with `impit` TLS impersonation (REST/handoff) gave the same result; Chrome 148/149 map to `chrome142` under `impit`; occasional transient Gateway `op9` on rapid repeated IDENTIFY resolved on retry. Details in `REPORT.md` section 10 / `REPORT.ja.md`.
- Public API TLS metadata (2026-12-21): `/api/v1/tls/:profile` and a `tls` block in identity/properties/profile-detail responses expose per-backend targets (`curl_cffi`, `impit`, `primp`, `rnet`, `wreq`, `tls_client`), recommended backend/target, and priority; Cloudflare Workers cannot change their own TLS fingerprint, so these are for the local Python `create_tls_session()`. Deployed to `mee.bar`.
- Public API OS/platform coverage (2026-12-21): added `/api/v1/platforms` and `/api/v1/platforms/:platform` (Windows 15, macOS 16, Linux 15, Android 9, iOS 5; 60 total), `facets` + filter validation/aliases on `/api/v1/profiles`, OS examples in the root `/api` document, and a `Platforms & OS` selector/profile browser on the landing page; Worker tests 89. Deployed to `mee.bar`.
- General authenticated E2E (login/IDENTIFY outside the handoff test) remains unrun; no credential search was performed.

## Generated files and temporary artifacts

The repository contains source, tests, documentation, and the Cloudflare Worker in `worker/`. Python bytecode caches (`discord_identity/__pycache__/`, `tests/__pycache__/`) and Worker caches (`worker/node_modules/`, `worker/.wrangler/`) are generated by test/build runs and should not be committed.

Temporary research artifacts, downloaded packages, and local captures are not part of the repository. Never commit them or include tokens, cookies, or headers in fixtures, logs, or reports.

## Unverified hypotheses / future work

Treat these as **unverified possibilities**, not implemented guarantees. Never present them as working fixes, and never test them with a valuable token.

- **Chrome → Desktop handoff:** REST-only handoff from a Chrome 142 Windows token to `discord-desktop-stable-windows` was live-verified on 2026-12-21: create with the exact Chrome 142 identity, exchange with a Desktop identity, new Desktop token REST 200 and Gateway READY, source token still 200 at +40s, and `/auth/sessions` showed a new Discord Client session. A follow-up chain `Chrome 142 → Desktop → Firefox → Edge → iPhone → Android` also succeeded at every hop, with all six tokens REST 200 at +20s and target-platform sessions in `/auth/sessions`. This contradicts an earlier observation that Chrome-origin handoff tokens always expired; those failures may have been caused by an identity mismatch (UA/client hints/XSP/TLS). Only one token/account was tested, so do not treat this as universal. Use a disposable account/token, preserve the source client's exact headers for creation, and require Gateway READY + authenticated REST + source-session survival before treating another browser/channel combination as viable.
- Desktop channel identity freshness (small `os_version` / `os_build_revision` / `native_build_number` / `browser_version` differences over long sessions) is not fully established.
- `X-Routing-Key` / `X-Discord-TC` are observed optional client headers; they are not generated by default and their server-side importance is unknown.
- Phoenix runtime host version / installation-specific values may differ from static defaults.
- Authenticated E2E outside the 2026-12-21 handoff test (general real-token login/IDENTIFY/REST) has not been run in this project; only public/token-free E2E and Gateway HELLO were verified.

## Known limitations / open items

- General authenticated E2E (real token login/IDENTIFY/REST) has not been run; only the 2026-12-21 constrained handoff E2E was run with a verification token. No token is stored in this project.
- Phoenix runtime host version/installation fields are install-dependent; verify with a real Phoenix capture if possible.
- `cordapi` and `sockets.lol` can disagree; current code prefers cordapi + manifest for stable Electron and sockets for channel-specific/native fields.
- `fetch_render_metrics()` samples assets; not all `/app` chunks are measured.
- Mobile app version/build defaults are examples; exact source values must be supplied for real mobile tokens.
- `cordapi` GET for Safari can return mojibake; do not use it as authoritative Safari UA.
- `X-Routing-Key`/`X-Discord-TC` are optional client-specific headers; not currently generated by default.

## Change checklist

Before finishing a change:

- [ ] `python3 -m compileall -q .` passes.
- [ ] `python3 -m unittest discover -s tests -v` passes (current baseline: 54).
- [ ] No tokens, cookies, fingerprints, or API keys added to source/tests/logs/commits.
- [ ] New profiles have UA/hints/XSP/Gateway tests.
- [ ] Provider changes keep retry/encoding behavior and fallback paths.
- [ ] README and AGENTS.md updated when behavior, profiles, or sources change.
- [ ] No unrelated refactors or changes outside this repository.
